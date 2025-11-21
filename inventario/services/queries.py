from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

from ..models.domain import (
    Item,
    Location,
    StockBalance,
    StockBatch,
)


@dataclass
class QueryResult:
    ok: bool
    detail: str = ""
    data: object | None = None


# ---------------------------------
# Utilidades de bajo nivel
# ---------------------------------
@transaction.atomic
def ensure_balance_row(*, item: Item, location: Location) -> StockBalance:
    bal, _ = StockBalance.objects.select_for_update().get_or_create(
        item=item, location=location, defaults={"on_hand": Decimal("0.00"), "reserved": Decimal("0.00")}
    )
    return bal


@transaction.atomic
def ensure_batch_row(*, item: Item, location: Location, code: str = "") -> StockBatch:
    batch, _ = StockBatch.objects.select_for_update().get_or_create(
        item=item, location=location, code=code or "", defaults={"qty_on_hand": Decimal("0.00"), "qty_reserved": Decimal("0.00")}
    )
    return batch


@transaction.atomic
def adjust_balance(*, item: Item, location: Location, delta_on_hand: Decimal = Decimal("0"), delta_reserved: Decimal = Decimal("0")) -> QueryResult:
    bal = ensure_balance_row(item=item, location=location)
    new_on = (bal.on_hand or Decimal("0")) + Decimal(delta_on_hand)
    new_res = (bal.reserved or Decimal("0")) + Decimal(delta_reserved)
    if new_on < 0 or new_res < 0:
        return QueryResult(False, "Saldo insuficiente en ubicación.", data={"on_hand": bal.on_hand, "reserved": bal.reserved})
    bal.on_hand = new_on
    bal.reserved = new_res
    bal.save(update_fields=["on_hand", "reserved", "updated_at"])
    return QueryResult(True, data=bal)


@transaction.atomic
def adjust_batch(*, item: Item, location: Location, code: str, delta_on_hand: Decimal = Decimal("0"), delta_reserved: Decimal = Decimal("0")) -> QueryResult:
    batch = ensure_batch_row(item=item, location=location, code=code or "")
    new_on = (batch.qty_on_hand or Decimal("0")) + Decimal(delta_on_hand)
    new_res = (batch.qty_reserved or Decimal("0")) + Decimal(delta_reserved)
    if new_on < 0 or new_res < 0:
        return QueryResult(False, "Lote con saldo insuficiente.", data={"on_hand": batch.qty_on_hand, "reserved": batch.qty_reserved})
    batch.qty_on_hand = new_on
    batch.qty_reserved = new_res
    batch.save(update_fields=["qty_on_hand", "qty_reserved", "updated_at"])
    return QueryResult(True, data=batch)


def available_in_balance(bal: StockBalance) -> Decimal:
    return (bal.on_hand or Decimal("0")) - (bal.reserved or Decimal("0"))


@transaction.atomic
def reserve_from_location(*, item: Item, location: Location, quantity: Decimal, batch_code: str = "") -> QueryResult:
    """
    Reserva cantidad en una ubicación (opcionalmente por lote).
    """
    if batch_code:
        rb = adjust_batch(item=item, location=location, code=batch_code, delta_reserved=Decimal(quantity))
        if not rb.ok:
            return rb
    bal = ensure_balance_row(item=item, location=location)
    if available_in_balance(bal) < Decimal(quantity):
        return QueryResult(False, "No hay disponibilidad suficiente para reservar.")
    return adjust_balance(item=item, location=location, delta_reserved=Decimal(quantity))


@transaction.atomic
def unreserve_from_location(*, item: Item, location: Location, quantity: Decimal, batch_code: str = "") -> QueryResult:
    if batch_code:
        rb = adjust_batch(item=item, location=location, code=batch_code, delta_reserved=Decimal(-quantity))
        if not rb.ok:
            return rb
    return adjust_balance(item=item, location=location, delta_reserved=Decimal(-quantity))


@transaction.atomic
def apply_out(*, item: Item, location: Location, quantity: Decimal, batch_code: str = "") -> QueryResult:
    if batch_code:
        rb = adjust_batch(item=item, location=location, code=batch_code, delta_on_hand=Decimal(-quantity), delta_reserved=Decimal(0))
        if not rb.ok:
            return rb
    return adjust_balance(item=item, location=location, delta_on_hand=Decimal(-quantity))


@transaction.atomic
def apply_in(*, item: Item, location: Location, quantity: Decimal, batch_code: str = "") -> QueryResult:
    if batch_code:
        rb = adjust_batch(item=item, location=location, code=batch_code, delta_on_hand=Decimal(quantity))
        if not rb.ok:
            return rb
    return adjust_balance(item=item, location=location, delta_on_hand=Decimal(quantity))
