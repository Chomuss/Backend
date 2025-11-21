from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..models.domain import Space, SpaceLayout, Booking, SpaceClosure, OccupancyLog


@dataclass
class ValidationResult:
    ok: bool
    detail: str = ""


def _ok() -> ValidationResult:
    return ValidationResult(True, "")


def _fail(msg: str) -> ValidationResult:
    return ValidationResult(False, msg)


# ------------------------------
# Helpers de intervalos
# ------------------------------
def validate_window(start_at, end_at) -> ValidationResult:
    if not start_at or not end_at:
        return _fail("Debe indicar start_at y end_at.")
    if start_at >= end_at:
        return _fail("La ventana temporal es inválida (start_at >= end_at).")
    return _ok()


def _conflicting_bookings_qs(
    *, space_id: int, start_at, end_at, exclude_booking_id: Optional[int] = None
):
    qs = Booking.objects.filter(
        space_id=space_id,
        is_deleted=False,
        status__in=["REQUESTED", "CONFIRMED"],
        start_at__lt=end_at,
        end_at__gt=start_at,
    )
    if exclude_booking_id:
        qs = qs.exclude(id=exclude_booking_id)
    return qs


def _active_closures_qs(*, space_id: int, start_at, end_at):
    return SpaceClosure.objects.filter(
        space_id=space_id,
        is_deleted=False,
        starts_at__lt=end_at,
        ends_at__gt=start_at,
    )


# ------------------------------
# Validación de Booking
# ------------------------------
def validate_booking_create(
    *,
    space: Space,
    start_at,
    end_at,
    occupant_count: int = 0,
    layout_id: Optional[int] = None,
) -> ValidationResult:
    w = validate_window(start_at, end_at)
    if not w.ok:
        return w

    if not space.is_active:
        return _fail("El espacio no está activo.")
    if occupant_count is not None and occupant_count < 0:
        return _fail("occupant_count no puede ser negativo.")
    if space.capacity and occupant_count and occupant_count > space.capacity:
        return _fail("La capacidad supera el máximo del espacio.")

    if _active_closures_qs(space_id=space.id, start_at=start_at, end_at=end_at).exists():
        return _fail("El espacio está cerrado en la ventana indicada.")

    if _conflicting_bookings_qs(space_id=space.id, start_at=start_at, end_at=end_at).exists():
        return _fail("Existe otra reserva que se solapa con la ventana indicada.")

    if layout_id:
        lay = SpaceLayout.objects.filter(id=layout_id, space=space).first()
        if not lay:
            return _fail("El layout indicado no pertenece al espacio.")
        if lay.seats and occupant_count and occupant_count > lay.seats:
            return _fail("El layout no soporta la cantidad de ocupantes.")
    return _ok()


def validate_booking_patch(*, booking: Booking, patch: dict) -> ValidationResult:
    start_at = patch.get("start_at", booking.start_at)
    end_at = patch.get("end_at", booking.end_at)
    occupant_count = patch.get("occupant_count", booking.occupant_count)
    layout_id = patch.get("layout_id", getattr(booking.layout, "id", None))

    w = validate_window(start_at, end_at)
    if not w.ok:
        return w

    sp = booking.space
    if not sp.is_active:
        return _fail("El espacio no está activo.")

    if occupant_count is not None and occupant_count < 0:
        return _fail("occupant_count no puede ser negativo.")
    if sp.capacity and occupant_count and occupant_count > sp.capacity:
        return _fail("La capacidad supera el máximo del espacio.")

    if _active_closures_qs(space_id=sp.id, start_at=start_at, end_at=end_at).exists():
        return _fail("El espacio está cerrado en la ventana indicada.")

    if _conflicting_bookings_qs(
        space_id=sp.id, start_at=start_at, end_at=end_at, exclude_booking_id=booking.id
    ).exists():
        return _fail("Existe otra reserva que se solapa con la ventana indicada.")

    if layout_id:
        lay = SpaceLayout.objects.filter(id=layout_id, space=sp).first()
        if not lay:
            return _fail("El layout indicado no pertenece al espacio.")
        if lay.seats and occupant_count and occupant_count > lay.seats:
            return _fail("El layout no soporta la cantidad de ocupantes.")
    return _ok()


# ------------------------------
# Validación de cierre
# ------------------------------
def validate_closure_create(*, space: Space, starts_at, ends_at) -> ValidationResult:
    w = validate_window(starts_at, ends_at)
    if not w.ok:
        return w
    if Booking.objects.filter(
        space=space,
        is_deleted=False,
        status__in=["REQUESTED", "CONFIRMED"],
        start_at__lt=ends_at,
        end_at__gt=starts_at,
    ).exists():
        return _fail("Existen reservas activas que se solapan con el cierre.")
    return _ok()


# ------------------------------
# Validación de ocupación
# ------------------------------
def validate_occupancy_log(
    *,
    space: Space,
    start_at,
    end_at,
    measured_count: int = 0,
    booking: Optional[Booking] = None,
) -> ValidationResult:
    w = validate_window(start_at, end_at)
    if not w.ok:
        return w
    if measured_count is not None and measured_count < 0:
        return _fail("measured_count debe ser >= 0.")
    if booking:
        if booking.space_id != space.id:
            return _fail("El booking no corresponde al espacio.")
        if not (booking.start_at < end_at and booking.end_at > start_at):
            return _fail("El booking no intersecta la ventana indicada.")
    return _ok()
