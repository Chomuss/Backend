from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from django.db import transaction

from ..models.domain import (
    Space,
    SpaceLayout,
    SpaceEquipment,
    Booking,
    SpaceClosure,
    OccupancyLog,
)
from .validators import (
    validate_booking_create,
    validate_booking_patch,
    validate_closure_create,
    validate_occupancy_log,
)


@dataclass
class CommandResult:
    ok: bool
    data: Any = None
    detail: str = ""


def _ok(data=None) -> CommandResult:
    return CommandResult(True, data=data)


def _fail(msg: str) -> CommandResult:
    return CommandResult(False, detail=msg)


# ======================================================
# Spaces
# ======================================================
@transaction.atomic
def create_space(
    *,
    code: str,
    name: str,
    kind: str = "CLASSROOM",
    building: str = "",
    floor: str = "",
    capacity: int = 0,
    is_active: bool = True,
    features: Optional[dict] = None,
    notes: str = "",
) -> CommandResult:
    if Space.objects.filter(code=code).exists():
        return _fail("Ya existe un espacio con ese code.")
    sp = Space.objects.create(
        code=code,
        name=name,
        kind=kind,
        building=building,
        floor=floor,
        capacity=capacity or 0,
        is_active=is_active,
        features=features or {},
        notes=notes or "",
    )
    return _ok(sp)


@transaction.atomic
def update_space(*, space_id: int, patch: dict) -> CommandResult:
    sp = Space.objects.filter(id=space_id, is_deleted=False).first()
    if not sp:
        return _fail("Espacio no encontrado.")
    mutable = {"name", "kind", "building", "floor", "capacity", "is_active", "features", "notes"}
    changed = False
    for k, v in patch.items():
        if k in mutable:
            setattr(sp, k, v)
            changed = True
    if changed:
        sp.save()
    return _ok(sp)


# ======================================================
# Layouts / Equipment
# ======================================================
@transaction.atomic
def add_layout(
    *, space_id: int, code: str, name: str, seats: int = 0, layout_map: Optional[dict] = None, is_default: bool = False
) -> CommandResult:
    sp = Space.objects.filter(id=space_id, is_deleted=False).first()
    if not sp:
        return _fail("Espacio no encontrado.")
    if SpaceLayout.objects.filter(space=sp, code=code).exists():
        return _fail("Ya existe un layout con ese code en el espacio.")
    lay = SpaceLayout.objects.create(
        space=sp, code=code, name=name, seats=seats or 0, layout_map=layout_map or {}, is_default=is_default
    )
    if is_default:
        SpaceLayout.objects.filter(space=sp).exclude(id=lay.id).update(is_default=False)
    return _ok(lay)


@transaction.atomic
def set_default_layout(*, layout_id: int) -> CommandResult:
    lay = SpaceLayout.objects.select_related("space").filter(id=layout_id).first()
    if not lay:
        return _fail("Layout no encontrado.")
    SpaceLayout.objects.filter(space=lay.space).update(is_default=False)
    lay.is_default = True
    lay.save(update_fields=["is_default", "updated_at"])
    return _ok(lay)


@transaction.atomic
def add_equipment(
    *, space_id: int, type: str, name: str = "", count: int = 1, notes: str = ""
) -> CommandResult:
    sp = Space.objects.filter(id=space_id, is_deleted=False).first()
    if not sp:
        return _fail("Espacio no encontrado.")
    eq, created = SpaceEquipment.objects.get_or_create(
        space=sp, type=type, name=name or "", defaults={"count": max(0, int(count or 0)), "notes": notes or ""}
    )
    if not created:
        eq.count = max(0, int(count or eq.count))
        eq.notes = notes or eq.notes
        eq.save(update_fields=["count", "notes", "updated_at"])
    return _ok(eq)


# ======================================================
# Bookings
# ======================================================
@transaction.atomic
def create_booking(
    *,
    space_id: int,
    title: str,
    start_at,
    end_at,
    occupant_count: int = 0,
    layout_id: Optional[int] = None,
    purpose: str = "",
    created_by=None,
) -> CommandResult:
    sp = Space.objects.filter(id=space_id, is_deleted=False).first()
    if not sp:
        return _fail("Espacio no encontrado.")

    v = validate_booking_create(
        space=sp, start_at=start_at, end_at=end_at, occupant_count=occupant_count, layout_id=layout_id
    )
    if not v.ok:
        return _fail(v.detail)

    bk = Booking.objects.create(
        space=sp,
        title=title,
        start_at=start_at,
        end_at=end_at,
        occupant_count=occupant_count or 0,
        layout_id=layout_id,
        purpose=purpose or "",
        status="REQUESTED",
        created_by=created_by,
    )
    return _ok(bk)


@transaction.atomic
def update_booking(*, booking_id: int, patch: dict) -> CommandResult:
    bk = Booking.objects.filter(id=booking_id, is_deleted=False).first()
    if not bk:
        return _fail("Reserva no encontrada.")

    v = validate_booking_patch(booking=bk, patch=patch)
    if not v.ok:
        return _fail(v.detail)

    mutable = {"title", "start_at", "end_at", "occupant_count", "layout_id", "purpose"}
    changed = False
    for k, val in patch.items():
        if k in mutable:
            setattr(bk, k, val)
            changed = True
    if changed:
        bk.save()
    return _ok(bk)


@transaction.atomic
def confirm_booking(*, booking_id: int) -> CommandResult:
    bk = Booking.objects.filter(id=booking_id, is_deleted=False).select_related("space").first()
    if not bk:
        return _fail("Reserva no encontrada.")
    if bk.status not in {"REQUESTED"}:
        return _fail("Solo se puede confirmar desde estado REQUESTED.")
    v = validate_booking_patch(booking=bk, patch={})
    if not v.ok:
        return _fail(v.detail)
    bk.mark_confirmed()
    return _ok(bk)


@transaction.atomic
def cancel_booking(*, booking_id: int, reason: str = "") -> CommandResult:
    bk = Booking.objects.filter(id=booking_id, is_deleted=False).first()
    if not bk:
        return _fail("Reserva no encontrada.")
    if bk.status in {"CANCELLED", "COMPLETED"}:
        return _ok(bk)
    bk.mark_cancelled(reason)
    return _ok(bk)


@transaction.atomic
def complete_booking(*, booking_id: int) -> CommandResult:
    bk = Booking.objects.filter(id=booking_id, is_deleted=False).first()
    if not bk:
        return _fail("Reserva no encontrada.")
    if bk.status not in {"CONFIRMED"}:
        return _fail("Solo se puede completar una reserva confirmada.")
    bk.mark_completed()
    return _ok(bk)


# ======================================================
# Cierres
# ======================================================
@transaction.atomic
def create_closure(*, space_id: int, reason: str = "", starts_at=None, ends_at=None) -> CommandResult:
    sp = Space.objects.filter(id=space_id, is_deleted=False).first()
    if not sp:
        return _fail("Espacio no encontrado.")
    v = validate_closure_create(space=sp, starts_at=starts_at, ends_at=ends_at)
    if not v.ok:
        return _fail(v.detail)
    cl = SpaceClosure.objects.create(space=sp, reason=reason or "", starts_at=starts_at, ends_at=ends_at)
    return _ok(cl)


@transaction.atomic
def cancel_closure(*, closure_id: int) -> CommandResult:
    cl = SpaceClosure.objects.filter(id=closure_id, is_deleted=False).first()
    if not cl:
        return _fail("Cierre no encontrado.")
    cl.delete()
    return _ok(True)


# ======================================================
# Ocupación
# ======================================================
@transaction.atomic
def log_occupancy(
    *,
    space_id: int,
    start_at,
    end_at,
    measured_count: int = 0,
    booking_id: Optional[int] = None,
    source: str = "MANUAL",
    notes: str = "",
) -> CommandResult:
    sp = Space.objects.filter(id=space_id, is_deleted=False).first()
    if not sp:
        return _fail("Espacio no encontrado.")
    bk = None
    if booking_id:
        bk = Booking.objects.filter(id=booking_id, is_deleted=False).first()
        if not bk:
            return _fail("Reserva indicada no existe.")
    v = validate_occupancy_log(space=sp, start_at=start_at, end_at=end_at, measured_count=measured_count, booking=bk)
    if not v.ok:
        return _fail(v.detail)
    lg = OccupancyLog.objects.create(
        space=sp,
        booking=bk,
        start_at=start_at,
        end_at=end_at,
        measured_count=measured_count or 0,
        source=source or "MANUAL",
        notes=notes or "",
    )
    return _ok(lg)
