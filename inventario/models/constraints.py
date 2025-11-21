from __future__ import annotations

from django.db import models
from django.db.models import Q, CheckConstraint

# =========================
# Catálogos / enums 
# =========================
UOMS = ("UNIT", "BOX", "PACK", "KG", "L", "M")
LOCATION_KINDS = ("WAREHOUSE", "ROOM", "CABINET", "SHELF")
ITEM_STATUSES = ("ACTIVE", "INACTIVE", "DISCONTINUED")

MOVE_TYPES = ("IN", "OUT", "INTERNAL", "ADJUSTMENT")
MOVE_STATUSES = ("DRAFT", "CONFIRMED", "DONE", "CANCELLED")

RESERVATION_STATUSES = ("PENDING", "ALLOCATED", "FULFILLED", "CANCELLED")
COUNT_STATUSES = ("OPEN", "IN_PROGRESS", "CLOSED")

# =========================
# Índices y constraints por modelo
# =========================

CATEGORY_INDEXES = [
    models.Index(fields=["slug"], name="ix_itemcat_slug"),
    models.Index(fields=["parent"], name="ix_itemcat_parent"),
]

ITEM_CONSTRAINTS = [
    CheckConstraint(check=Q(status__in=ITEM_STATUSES), name="ck_item_status"),
    CheckConstraint(check=Q(uom__in=UOMS), name="ck_item_uom"),
    CheckConstraint(check=Q(reorder_point__gte=0), name="ck_item_reorder_ge0"),
    CheckConstraint(check=Q(min_stock__gte=0), name="ck_item_minstock_ge0"),
]
ITEM_INDEXES = [
    models.Index(fields=["sku"], name="ix_item_sku"),
    models.Index(fields=["name"], name="ix_item_name"),
    models.Index(fields=["status"], name="ix_item_status"),
    models.Index(fields=["category"], name="ix_item_category"),
]

LOCATION_CONSTRAINTS = [
    CheckConstraint(check=Q(kind__in=LOCATION_KINDS), name="ck_loc_kind"),
]
LOCATION_INDEXES = [
    models.Index(fields=["code"], name="ix_loc_code"),
    models.Index(fields=["path"], name="ix_loc_path"),
    models.Index(fields=["parent"], name="ix_loc_parent"),
    models.Index(fields=["is_active"], name="ix_loc_active"),
]

BALANCE_CONSTRAINTS = [
    CheckConstraint(check=Q(on_hand__gte=0), name="ck_bal_onhand_ge0"),
    CheckConstraint(check=Q(reserved__gte=0), name="ck_bal_reserved_ge0"),
]
BALANCE_INDEXES = [
    models.Index(fields=["item", "location"], name="ix_bal_item_loc"),
    models.Index(fields=["on_hand"], name="ix_bal_onhand"),
]

BATCH_CONSTRAINTS = [
    CheckConstraint(check=Q(qty_on_hand__gte=0), name="ck_batch_onhand_ge0"),
    CheckConstraint(check=Q(qty_reserved__gte=0), name="ck_batch_reserved_ge0"),
]
BATCH_INDEXES = [
    models.Index(fields=["item", "location", "code"], name="ix_batch_item_loc_code"),
    models.Index(fields=["expiration_date"], name="ix_batch_expiry"),
]

MOVE_CONSTRAINTS = [
    CheckConstraint(check=Q(type__in=MOVE_TYPES), name="ck_move_type"),
    CheckConstraint(check=Q(status__in=MOVE_STATUSES), name="ck_move_status"),
    CheckConstraint(check=Q(quantity__gt=0), name="ck_move_qty_gt0"),
]
MOVE_INDEXES = [
    models.Index(fields=["type"], name="ix_move_type"),
    models.Index(fields=["status"], name="ix_move_status"),
    models.Index(fields=["item"], name="ix_move_item"),
    models.Index(fields=["from_location"], name="ix_move_from"),
    models.Index(fields=["to_location"], name="ix_move_to"),
    models.Index(fields=["done_at"], name="ix_move_done"),
    models.Index(fields=["created_at"], name="ix_move_created"),
]

RESERVATION_CONSTRAINTS = [
    CheckConstraint(check=Q(status__in=RESERVATION_STATUSES), name="ck_rsv_status"),
    CheckConstraint(check=Q(quantity__gt=0), name="ck_rsv_qty_gt0"),
]
RESERVATION_INDEXES = [
    models.Index(fields=["item", "location"], name="ix_rsv_item_loc"),
    models.Index(fields=["status"], name="ix_rsv_status"),
    models.Index(fields=["expires_at"], name="ix_rsv_expires"),
    models.Index(fields=["created_at"], name="ix_rsv_created"),
]

COUNT_CONSTRAINTS = [
    CheckConstraint(check=Q(status__in=COUNT_STATUSES), name="ck_cnt_status"),
]
COUNT_INDEXES = [
    models.Index(fields=["location"], name="ix_cnt_location"),
    models.Index(fields=["scheduled_at"], name="ix_cnt_sched"),
    models.Index(fields=["status"], name="ix_cnt_status"),
]

COUNTLINE_CONSTRAINTS = [
    CheckConstraint(check=Q(system_qty__gte=0), name="ck_cntl_sys_ge0"),
    CheckConstraint(check=Q(counted_qty__gte=0), name="ck_cntl_cnt_ge0"),
]
COUNTLINE_INDEXES = [
    models.Index(fields=["count", "item"], name="ix_cntl_count_item"),
]
