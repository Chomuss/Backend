from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from ..models.domain import (
    Item,
    Location,
    StockMove,
    Reservation,
    InventoryCount,
    InventoryCountLine,
)
from .validators import (
    validate_item_payload,
    validate_location_payload,
    validate_move_payload,
    validate_reservation_payload,
    validate_count_line,
)
from .queries import (
    reserve_from_location,
    unreserve_from_location,
    apply_in,
    apply_out,
)


@dataclass
class CommandResult:
    ok: bool
    detail: str = ""
    data: object | None = None


def _ok(data=None) -> CommandResult:
    return CommandResult(True, data=data)


def _fail(detail: str) -> CommandResult:
    return CommandResult(False, detail=detail)


# =====================================================
# Catálogo (Items / Locations)
# =====================================================
@transaction.atomic
def upsert_item(
    *,
    sku: str,
    name: str,
    uom: str = "UNIT",
    status: str = "ACTIVE",
    category_id: int | None = None,
    reorder_point: Decimal | int | float = 0,
    min_stock: Decimal | int | float = 0,
    track_lot: bool = False,
    track_expiry: bool = False,
    default_location_id: int | None = None,
) -> CommandResult:
    vr = validate_item_payload(
        sku=sku,
        name=name,
        uom=uom,
        status=status,
        reorder_point=reorder_point,
        min_stock=min_stock,
    )
    if not vr.ok:
        return _fail(vr.detail)

    item = Item.objects.filter(sku=sku).first()
    payload = dict(
        name=name,
        uom=uom,
        status=status,
        category_id=category_id,
        reorder_point=reorder_point or 0,
        min_stock=min_stock or 0,
        track_lot=track_lot,
        track_expiry=track_expiry,
        default_location_id=default_location_id,
    )
    if item:
        for k, v in payload.items():
            setattr(item, k, v)
        item.save()
    else:
        item = Item.objects.create(sku=sku, **payload)
    return _ok(item)


@transaction.atomic
def upsert_location(
    *,
    code: str,
    name: str,
    kind: str = "WAREHOUSE",
    parent_id: int | None = None,
) -> CommandResult:
    vr = validate_location_payload(code=code, name=name, kind=kind)
    if not vr.ok:
        return _fail(vr.detail)

    parent = None
    if parent_id:
        parent = Location.objects.filter(id=parent_id).first()
        if not parent:
            return _fail("Ubicación padre no existe.")
    path = f"/{code.upper()}" if not parent else f"{parent.path}/{code.upper()}"

    loc = Location.objects.filter(code=code).first()
    if loc:
        loc.name = name
        loc.kind = kind
        loc.parent = parent
        loc.path = path
        loc.save()
    else:
        loc = Location.objects.create(code=code, name=name, kind=kind, parent=parent, path=path)
    return _ok(loc)


# =====================================================
# Movimientos de stock
# =====================================================
def _get_item_and_locs(item_id: int, from_location_id: int | None, to_location_id: int | None):
    item = Item.objects.filter(id=item_id, is_deleted=False).first()
    if not item:
        return None, None, None, "Ítem no encontrado."
    fl = None
    tl = None
    if from_location_id:
        fl = Location.objects.filter(id=from_location_id, is_deleted=False).first()
        if not fl:
            return None, None, None, "from_location no existe."
    if to_location_id:
        tl = Location.objects.filter(id=to_location_id, is_deleted=False).first()
        if not tl:
            return None, None, None, "to_location no existe."
    return item, fl, tl, ""


@transaction.atomic
def create_move(
    *,
    type: str,
    item_id: int,
    quantity,
    from_location_id: int | None = None,
    to_location_id: int | None = None,
    batch_code: str = "",
    reference: str = "",
    note: str = "",
    actor=None,
) -> CommandResult:
    vr = validate_move_payload(
        type=type,
        status="DRAFT",
        quantity=quantity,
        from_location_id=from_location_id,
        to_location_id=to_location_id,
    )
    if not vr.ok:
        return _fail(vr.detail)
    item, fl, tl, err = _get_item_and_locs(item_id, from_location_id, to_location_id)
    if err:
        return _fail(err)

    mv = StockMove.objects.create(
        type=type,
        status="DRAFT",
        item=item,
        quantity=quantity,
        from_location=fl,
        to_location=tl,
        batch_code=batch_code or "",
        reference=reference or "",
        note=note or "",
        created_by=actor,
    )
    return _ok(mv)


@transaction.atomic
def confirm_move(*, move_id: int) -> CommandResult:
    mv = StockMove.objects.select_for_update().filter(id=move_id).first()
    if not mv:
        return _fail("Movimiento no encontrado.")
    if mv.status not in {"DRAFT"}:
        return _fail("Solo se puede confirmar un movimiento en DRAFT.")

    if mv.type in {"OUT", "INTERNAL"} and mv.from_location_id:
        rr = reserve_from_location(
            item=mv.item,
            location=mv.from_location,
            quantity=Decimal(mv.quantity),
            batch_code=mv.batch_code,
        )
        if not rr.ok:
            return _fail(rr.detail)

    mv.status = "CONFIRMED"
    mv.save(update_fields=["status", "updated_at"])
    return _ok(mv)


@transaction.atomic
def cancel_move(*, move_id: int, reason: str = "") -> CommandResult:
    mv = StockMove.objects.select_for_update().filter(id=move_id).first()
    if not mv:
        return _fail("Movimiento no encontrado.")
    if mv.status == "DONE":
        return _fail("No se puede cancelar un movimiento ya aplicado.")
    if mv.status == "CONFIRMED" and mv.type in {"OUT", "INTERNAL"} and mv.from_location_id:
        ur = unreserve_from_location(
            item=mv.item,
            location=mv.from_location,
            quantity=Decimal(mv.quantity),
            batch_code=mv.batch_code,
        )
        if not ur.ok:
            return _fail(ur.detail)
    mv.status = "CANCELLED"
    mv.note = (mv.note or "")
    if reason:
        mv.note = f"{mv.note} | Cancelado: {reason}"[:240]
    mv.save(update_fields=["status", "note", "updated_at"])
    return _ok(mv)


@transaction.atomic
def complete_move(*, move_id: int) -> CommandResult:
    mv = StockMove.objects.select_for_update().filter(id=move_id).first()
    if not mv:
        return _fail("Movimiento no encontrado.")
    if mv.status not in {"CONFIRMED", "DRAFT"}:
        return _fail("Solo se puede completar un movimiento DRAFT o CONFIRMED.")
    qty = Decimal(mv.quantity)

    if mv.status == "DRAFT" and mv.type in {"OUT", "INTERNAL"} and mv.from_location_id:
        rr = reserve_from_location(
            item=mv.item,
            location=mv.from_location,
            quantity=qty,
            batch_code=mv.batch_code,
        )
        if not rr.ok:
            return _fail(rr.detail)

    if mv.type == "IN":
        if not mv.to_location_id:
            return _fail("IN requiere to_location.")
        ar = apply_in(item=mv.item, location=mv.to_location, quantity=qty, batch_code=mv.batch_code)
        if not ar.ok:
            return _fail(ar.detail)

    elif mv.type == "OUT":
        if not mv.from_location_id:
            return _fail("OUT requiere from_location.")
        ur = unreserve_from_location(item=mv.item, location=mv.from_location, quantity=qty, batch_code=mv.batch_code)
        if not ur.ok:
            return _fail(ur.detail)
        ao = apply_out(item=mv.item, location=mv.from_location, quantity=qty, batch_code=mv.batch_code)
        if not ao.ok:
            return _fail(ao.detail)

    elif mv.type == "INTERNAL":
        if not (mv.from_location_id and mv.to_location_id):
            return _fail("INTERNAL requiere from_location y to_location.")
        ur = unreserve_from_location(item=mv.item, location=mv.from_location, quantity=qty, batch_code=mv.batch_code)
        if not ur.ok:
            return _fail(ur.detail)
        ao = apply_out(item=mv.item, location=mv.from_location, quantity=qty, batch_code=mv.batch_code)
        if not ao.ok:
            return _fail(ao.detail)
        ai = apply_in(item=mv.item, location=mv.to_location, quantity=qty, batch_code=mv.batch_code)
        if not ai.ok:
            return _fail(ai.detail)

    elif mv.type == "ADJUSTMENT":
        if mv.to_location_id and not mv.from_location_id:
            ai = apply_in(item=mv.item, location=mv.to_location, quantity=qty, batch_code=mv.batch_code)
            if not ai.ok:
                return _fail(ai.detail)
        elif mv.from_location_id and not mv.to_location_id:
            ao = apply_out(item=mv.item, location=mv.from_location, quantity=qty, batch_code=mv.batch_code)
            if not ao.ok:
                return _fail(ao.detail)
        else:
            return _fail("ADJUSTMENT inválido (indique solo from o solo to).")

    mv.status = "DONE"
    mv.done_at = timezone.now()
    mv.save(update_fields=["status", "done_at", "updated_at"])
    return _ok(mv)


# =====================================================
# Reservas
# =====================================================
@transaction.atomic
def create_reservation(
    *,
    item_id: int,
    location_id: int,
    quantity,
    target_ct_id: int | None = None,
    target_id: int | None = None,
    reference: str = "",
    expires_at=None,
) -> CommandResult:
    vr = validate_reservation_payload(quantity=quantity, status="PENDING")
    if not vr.ok:
        return _fail(vr.detail)

    item = Item.objects.filter(id=item_id, is_deleted=False).first()
    if not item:
        return _fail("Ítem no encontrado.")
    loc = Location.objects.filter(id=location_id, is_deleted=False).first()
    if not loc:
        return _fail("Ubicación no encontrada.")

    rr = reserve_from_location(item=item, location=loc, quantity=Decimal(quantity))
    if not rr.ok:
        return _fail(rr.detail)

    rsv = Reservation.objects.create(
        item=item,
        location=loc,
        quantity=quantity,
        status="ALLOCATED",
        target_ct_id=target_ct_id,
        target_id=target_id,
        reference=reference or "",
        expires_at=expires_at,
    )
    return _ok(rsv)


@transaction.atomic
def cancel_reservation(*, reservation_id: int, reason: str = "") -> CommandResult:
    rsv = Reservation.objects.select_for_update().filter(id=reservation_id, is_deleted=False).first()
    if not rsv:
        return _fail("Reserva no encontrada.")
    if rsv.status in {"FULFILLED", "CANCELLED"}:
        return _fail("La reserva no se puede cancelar en su estado actual.")
    
    ur = unreserve_from_location(item=rsv.item, location=rsv.location, quantity=Decimal(rsv.quantity))
    if not ur.ok:
        return _fail(ur.detail)
    rsv.status = "CANCELLED"
    if reason:
        rsv.reference = f"{rsv.reference} | cancel:{reason}"[:140]
    rsv.save(update_fields=["status", "reference", "updated_at"])
    return _ok(rsv)


@transaction.atomic
def fulfill_reservation(*, reservation_id: int) -> CommandResult:
    rsv = Reservation.objects.select_for_update().filter(id=reservation_id, is_deleted=False).first()
    if not rsv:
        return _fail("Reserva no encontrada.")
    if rsv.status != "ALLOCATED":
        return _fail("Solo se pueden despachar reservas ALLOCATED.")

    qty = Decimal(rsv.quantity)
    ur = unreserve_from_location(item=rsv.item, location=rsv.location, quantity=qty)
    if not ur.ok:
        return _fail(ur.detail)
    ao = apply_out(item=rsv.item, location=rsv.location, quantity=qty)
    if not ao.ok:
        return _fail(ao.detail)

    rsv.status = "FULFILLED"
    rsv.fulfilled_at = timezone.now()
    rsv.save(update_fields=["status", "fulfilled_at", "updated_at"])
    return _ok(rsv)


# =====================================================
# Toma de inventario
# =====================================================
@transaction.atomic
def open_count(*, location_id: int, scheduled_at=None, note: str = "") -> CommandResult:
    loc = Location.objects.filter(id=location_id, is_deleted=False).first()
    if not loc:
        return _fail("Ubicación no encontrada.")
    cnt = InventoryCount.objects.create(location=loc, scheduled_at=scheduled_at, status="OPEN", note=note or "")
    return _ok(cnt)


@transaction.atomic
def add_count_line(*, count_id: int, item_id: int, system_qty, counted_qty) -> CommandResult:
    vr = validate_count_line(system_qty=system_qty, counted_qty=counted_qty)
    if not vr.ok:
        return _fail(vr.detail)
    cnt = InventoryCount.objects.select_for_update().filter(id=count_id).first()
    if not cnt:
        return _fail("Conteo no encontrado.")
    if cnt.status not in {"OPEN", "IN_PROGRESS"}:
        return _fail("El conteo no permite agregar líneas en su estado actual.")

    it = Item.objects.filter(id=item_id, is_deleted=False).first()
    if not it:
        return _fail("Ítem no encontrado.")

    line, created = InventoryCountLine.objects.get_or_create(
        count=cnt,
        item=it,
        defaults={
            "system_qty": system_qty,
            "counted_qty": counted_qty,
            "diff_qty": Decimal(counted_qty) - Decimal(system_qty),
        },
    )
    if not created:
        line.system_qty = system_qty
        line.counted_qty = counted_qty
        line.save(update_fields=["system_qty", "counted_qty", "diff_qty", "updated_at"])
    cnt.status = "IN_PROGRESS"
    cnt.save(update_fields=["status", "updated_at"])
    return _ok(line)


@transaction.atomic
def close_count(*, count_id: int, apply_adjustments: bool = True) -> CommandResult:
    cnt = InventoryCount.objects.select_for_update().filter(id=count_id).first()
    if not cnt:
        return _fail("Conteo no encontrado.")
    if cnt.status not in {"OPEN", "IN_PROGRESS"}:
        return _fail("El conteo no está en estado adecuado para cierre.")

    if apply_adjustments:
        for ln in cnt.lines.select_related("item").all():
            diff = Decimal(ln.diff_qty or 0)
            if diff == 0:
                continue
            if diff > 0:
                ai = apply_in(item=ln.item, location=cnt.location, quantity=diff)
                if not ai.ok:
                    return _fail(ai.detail)
            else:
                ao = apply_out(item=ln.item, location=cnt.location, quantity=abs(diff))
                if not ao.ok:
                    return _fail(ao.detail)

    cnt.status = "CLOSED"
    cnt.closed_at = timezone.now()
    cnt.save(update_fields=["status", "closed_at", "updated_at"])
    return _ok(cnt)
