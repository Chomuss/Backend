from __future__ import annotations

from decimal import Decimal
from typing import Optional

from django.db.models import F, Prefetch

from .models.domain import (
    Item,
    Location,
    StockBalance,
    StockBatch,
    StockMove,
    Reservation,
    InventoryCount,
    InventoryCountLine,
)


# ---------------------------
# Items / Catálogo
# ---------------------------
def list_items(*, q: str = "", status: Optional[str] = None, category_id: Optional[int] = None):
    qs = Item.objects.select_related("category", "default_location")
    if q := (q or "").strip():
        qs = qs.filter(name__icontains=q) | qs.filter(sku__icontains=q)
    if status:
        qs = qs.filter(status=status)
    if category_id:
        qs = qs.filter(category_id=category_id)
    return qs.order_by("sku")


def get_item_detail(item_id: int) -> Optional[Item]:
    return (
        Item.objects.select_related("category", "default_location")
        .prefetch_related(
            Prefetch("balances", queryset=StockBalance.objects.with_available().select_related("location")),
            Prefetch("batches", queryset=StockBatch.objects.available().select_related("location")),
        )
        .filter(id=item_id, is_deleted=False)
        .first()
    )


# ---------------------------
# Ubicaciones
# ---------------------------
def list_locations(*, q: str = "", kind: Optional[str] = None, active: Optional[bool] = None):
    qs = Location.objects.all()
    if q := (q or "").strip():
        qs = qs.filter(path__icontains=q) | qs.filter(code__icontains=q) | qs.filter(name__icontains=q)
    if kind:
        qs = qs.filter(kind=kind)
    if active is not None:
        qs = qs.filter(is_active=active)
    return qs.order_by("path")


# ---------------------------
# Saldos / Disponibilidad
# ---------------------------
def get_balance(item_id: int, location_id: int) -> Optional[StockBalance]:
    return StockBalance.objects.with_available().filter(item_id=item_id, location_id=location_id).first()


def get_available_global(item_id: int) -> Decimal:
    return StockBalance.objects.total_available(item_id=item_id)


def list_low_stock():
    return (
        StockBalance.objects.with_available()
        .select_related("item", "location")
        .filter(on_hand__lt=F("item__min_stock")) | StockBalance.objects.with_available().filter(on_hand__lt=F("item__reorder_point"))
    )


# ---------------------------
# Movimientos / Reservas
# ---------------------------
def list_moves(*, item_id: Optional[int] = None, status: Optional[str] = None, type: Optional[str] = None):
    qs = StockMove.objects.select_related("item", "from_location", "to_location", "created_by")
    if item_id:
        qs = qs.filter(item_id=item_id)
    if status:
        qs = qs.filter(status=status)
    if type:
        qs = qs.filter(type=type)
    return qs.order_by("-created_at", "-id")


def list_reservations(*, item_id: Optional[int] = None, status: Optional[str] = None):
    qs = Reservation.objects.select_related("item", "location")
    if item_id:
        qs = qs.filter(item_id=item_id)
    if status:
        qs = qs.filter(status=status)
    return qs.order_by("-created_at", "-id")


# ---------------------------
# Conteos
# ---------------------------
def get_count_detail(count_id: int) -> Optional[InventoryCount]:
    return (
        InventoryCount.objects.select_related("location")
        .prefetch_related(Prefetch("lines", queryset=InventoryCountLine.objects.select_related("item")))
        .filter(id=count_id)
        .first()
    )
