from __future__ import annotations

from decimal import Decimal
from typing import Optional

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .managers import (
    ItemManager,
    LocationManager,
    StockBalanceManager,
    StockBatchManager,
    StockMoveManager,
    ReservationManager,
    InventoryCountManager,
    InventoryCountLineManager,
)
from .constraints import (
    UOMS,
    LOCATION_KINDS,
    ITEM_STATUSES,
    MOVE_TYPES,
    MOVE_STATUSES,
    RESERVATION_STATUSES,
    COUNT_STATUSES,
    CATEGORY_INDEXES,
    ITEM_CONSTRAINTS,
    ITEM_INDEXES,
    LOCATION_CONSTRAINTS,
    LOCATION_INDEXES,
    BALANCE_CONSTRAINTS,
    BALANCE_INDEXES,
    BATCH_CONSTRAINTS,
    BATCH_INDEXES,
    MOVE_CONSTRAINTS,
    MOVE_INDEXES,
    RESERVATION_CONSTRAINTS,
    RESERVATION_INDEXES,
    COUNT_CONSTRAINTS,
    COUNT_INDEXES,
    COUNTLINE_CONSTRAINTS,
    COUNTLINE_INDEXES,
)


DECIMAL_CFG = dict(max_digits=12, decimal_places=2, default=Decimal("0.00"))


# =========================
# Bases
# =========================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteModel(models.Model):
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False): 
        if self.is_deleted:
            return
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at"])

    def hard_delete(self, using=None):  
        super().delete(using=using)  

# =========================
# Catálogo
# =========================
class ItemCategory(TimeStampedModel):
    parent = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="children"
    )
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True, default="")

    class Meta:
        db_table = "inv_category"
        ordering = ("slug",)
        indexes = CATEGORY_INDEXES

    def __str__(self) -> str:
        return self.slug


class Item(TimeStampedModel, SoftDeleteModel):
    sku = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=180)
    category = models.ForeignKey(ItemCategory, on_delete=models.SET_NULL, null=True, blank=True)
    uom = models.CharField(max_length=12, default="UNIT")  
    status = models.CharField(max_length=16, default="ACTIVE") 

    track_lot = models.BooleanField(default=False)
    track_expiry = models.BooleanField(default=False)

    reorder_point = models.DecimalField(**DECIMAL_CFG)
    min_stock = models.DecimalField(**DECIMAL_CFG)

    default_location = models.ForeignKey(
        "Location", on_delete=models.SET_NULL, null=True, blank=True, related_name="default_items"
    )

    objects = ItemManager()

    class Meta:
        db_table = "inv_item"
        ordering = ("sku",)
        constraints = ITEM_CONSTRAINTS
        indexes = ITEM_INDEXES

    def __str__(self) -> str:
        return f"{self.sku} · {self.name}"

    def clean(self):
        if self.uom not in UOMS:
            raise ValidationError("Unidad de medida inválida.")
        if self.status not in ITEM_STATUSES:
            raise ValidationError("Estado de ítem inválido.")


class Location(TimeStampedModel, SoftDeleteModel):
    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=140)
    kind = models.CharField(max_length=16, default="WAREHOUSE") 
    parent = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="children")
    path = models.CharField(max_length=360, unique=True, help_text="Ruta jerárquica calculada (p.ej. /WH/ZONE/A01)")
    is_active = models.BooleanField(default=True)

    objects = LocationManager()

    class Meta:
        db_table = "inv_location"
        ordering = ("path",)
        constraints = LOCATION_CONSTRAINTS
        indexes = LOCATION_INDEXES

    def __str__(self) -> str:
        return self.path or self.code

    def clean(self):
        if self.kind not in LOCATION_KINDS:
            raise ValidationError("Tipo de ubicación inválido.")


# =========================
# Saldos y Lotes
# =========================
class StockBalance(TimeStampedModel):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="balances")
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name="balances")
    on_hand = models.DecimalField(**DECIMAL_CFG)
    reserved = models.DecimalField(**DECIMAL_CFG)

    objects = StockBalanceManager()

    class Meta:
        db_table = "inv_balance"
        ordering = ("item_id", "location_id")
        unique_together = (("item", "location"),)
        constraints = BALANCE_CONSTRAINTS
        indexes = BALANCE_INDEXES

    def __str__(self) -> str:
        return f"{self.item.sku}@{self.location.code} = {self.on_hand} ({self.reserved} res.)"


class StockBatch(TimeStampedModel):
    """
    Lote/serie por ubicación. Si no se usa tracking de lotes, se puede dejar code vacío.
    """
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="batches")
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name="batches")
    code = models.CharField(max_length=80, blank=True, default="")
    expiration_date = models.DateField(null=True, blank=True)

    qty_on_hand = models.DecimalField(**DECIMAL_CFG)
    qty_reserved = models.DecimalField(**DECIMAL_CFG)

    objects = StockBatchManager()

    class Meta:
        db_table = "inv_batch"
        ordering = ("item_id", "location_id", "code")
        unique_together = (("item", "location", "code"),)
        constraints = BATCH_CONSTRAINTS
        indexes = BATCH_INDEXES

    def __str__(self) -> str:
        return f"{self.item.sku}@{self.location.code} [{self.code or '-'}]"


# =========================
# Movimientos
# =========================
class StockMove(TimeStampedModel):
    type = models.CharField(max_length=12, default="IN") 
    status = models.CharField(max_length=12, default="DRAFT")  

    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="moves")
    quantity = models.DecimalField(**DECIMAL_CFG)

    from_location = models.ForeignKey(
        Location, on_delete=models.PROTECT, null=True, blank=True, related_name="moves_from"
    )
    to_location = models.ForeignKey(
        Location, on_delete=models.PROTECT, null=True, blank=True, related_name="moves_to"
    )

    batch_code = models.CharField(max_length=80, blank=True, default="")
    reference = models.CharField(max_length=140, blank=True, default="")
    note = models.CharField(max_length=240, blank=True, default="")

    done_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="stock_moves_created"
    )

    objects = StockMoveManager()

    class Meta:
        db_table = "inv_move"
        ordering = ("-created_at", "-id")
        constraints = MOVE_CONSTRAINTS
        indexes = MOVE_INDEXES

    def __str__(self) -> str:
        return f"{self.type} {self.item.sku} x{self.quantity} [{self.status}]"

    def clean(self):
        if self.type not in MOVE_TYPES:
            raise ValidationError("Tipo de movimiento inválido.")
        if self.status not in MOVE_STATUSES:
            raise ValidationError("Estado de movimiento inválido.")


# =========================
# Reservas
# =========================
class Reservation(TimeStampedModel, SoftDeleteModel):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="reservations")
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name="reservations")
    quantity = models.DecimalField(**DECIMAL_CFG)
    status = models.CharField(max_length=12, default="PENDING")  

    target_ct = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    target_id = models.PositiveIntegerField(null=True, blank=True)
    target_object = GenericForeignKey("target_ct", "target_id")

    reference = models.CharField(max_length=140, blank=True, default="")
    expires_at = models.DateTimeField(null=True, blank=True)
    allocated_at = models.DateTimeField(null=True, blank=True)
    fulfilled_at = models.DateTimeField(null=True, blank=True)

    objects = ReservationManager()

    class Meta:
        db_table = "inv_reservation"
        ordering = ("-created_at", "-id")
        constraints = RESERVATION_CONSTRAINTS
        indexes = RESERVATION_INDEXES

    def __str__(self) -> str:
        return f"RESV {self.item.sku}@{self.location.code} {self.quantity} [{self.status}]"

    def clean(self):
        if self.status not in RESERVATION_STATUSES:
            raise ValidationError("Estado de reserva inválido.")


# =========================
# Toma de inventario
# =========================
class InventoryCount(TimeStampedModel):
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="counts")
    scheduled_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    status = models.CharField(max_length=16, default="OPEN")
    note = models.CharField(max_length=240, blank=True, default="")

    objects = InventoryCountManager()

    class Meta:
        db_table = "inv_count"
        ordering = ("-created_at", "-id")
        constraints = COUNT_CONSTRAINTS
        indexes = COUNT_INDEXES

    def __str__(self) -> str:
        return f"COUNT {self.location.code} [{self.status}]"

    def clean(self):
        if self.status not in COUNT_STATUSES:
            raise ValidationError("Estado de conteo inválido.")


class InventoryCountLine(TimeStampedModel):
    count = models.ForeignKey(InventoryCount, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="count_lines")

    system_qty = models.DecimalField(**DECIMAL_CFG)
    counted_qty = models.DecimalField(**DECIMAL_CFG)

    diff_qty = models.DecimalField(**DECIMAL_CFG)

    objects = InventoryCountLineManager()

    class Meta:
        db_table = "inv_count_line"
        ordering = ("count_id", "item_id")
        unique_together = (("count", "item"),)
        constraints = COUNTLINE_CONSTRAINTS
        indexes = COUNTLINE_INDEXES

    def __str__(self) -> str:
        return f"COUNT#{self.count_id} {self.item.sku}: {self.counted_qty} vs {self.system_qty}"

    def save(self, *args, **kwargs):
        self.diff_qty = (self.counted_qty or Decimal("0")) - (self.system_qty or Decimal("0"))
        super().save(*args, **kwargs)

MOVEMENT_STATUSES = ("DRAFT", "CONFIRMED", "COMPLETED", "CANCELLED")


class StockMovement(TimeStampedModel):
    """
    Movimiento de stock:
    - Transferencia: src_location y dst_location NO nulos.
    - Ingreso (ajuste/compra): src_location = NULL, dst_location != NULL.
    - Egreso (ajuste/despacho): src_location != NULL, dst_location = NULL.

    Los saldos se recalculan vía tareas (reconcile_balances), por eso el modelo
    no actualiza balances automáticamente.
    """
    item = models.ForeignKey("Item", on_delete=models.PROTECT, related_name="movements")

    src_location = models.ForeignKey(
        "Location", on_delete=models.PROTECT, null=True, blank=True, related_name="movements_as_source"
    )
    dst_location = models.ForeignKey(
        "Location", on_delete=models.PROTECT, null=True, blank=True, related_name="movements_as_destination"
    )

    quantity = models.DecimalField(max_digits=12, decimal_places=3)

    status = models.CharField(max_length=12, default="CONFIRMED")  
    effective_at = models.DateTimeField(default=timezone.now)

    reason = models.CharField(max_length=40, blank=True, default="")  
    metadata = models.JSONField(default=dict, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="stock_movements"
    )

    class Meta:
        db_table = "inv_stock_movement"
        ordering = ("-effective_at", "-id")
        indexes = [
            models.Index(fields=["item", "effective_at"], name="ix_stkmv_item_when"),
            models.Index(fields=["status", "effective_at"], name="ix_stkmv_status_when"),
            models.Index(fields=["src_location"], name="ix_stkmv_src"),
            models.Index(fields=["dst_location"], name="ix_stkmv_dst"),
        ]
        constraints = [
            models.CheckConstraint(check=models.Q(quantity__gt=0), name="ck_stkmv_qty_pos"),

            models.CheckConstraint(
                check=~(models.Q(src_location__isnull=True) & models.Q(dst_location__isnull=True)),
                name="ck_stkmv_has_endpoint",
            ),
            models.CheckConstraint(
                check=~models.Q(src_location=models.F("dst_location")),
                name="ck_stkmv_src_ne_dst",
            ),
        ]

    # ------------------------
    # Validaciones de dominio
    # ------------------------
    def clean(self):
        if self.status not in MOVEMENT_STATUSES:
            raise ValidationError("status inválido.")
        if self.quantity is None or self.quantity <= 0:
            raise ValidationError("quantity debe ser > 0.")
        if not self.src_location and not self.dst_location:
            raise ValidationError("Debe indicar src_location o dst_location.")
        if self.src_location and self.dst_location and self.src_location_id == self.dst_location_id:
            raise ValidationError("src_location y dst_location no pueden ser iguales.")

    # ------------------------
    # Helpers
    # ------------------------
    def is_transfer(self) -> bool:
        return bool(self.src_location_id and self.dst_location_id)

    def sign_for_location(self, location_id: int) -> int:
        """
        Devuelve +1 si la cantidad 'entra' a esa location, -1 si 'sale', 0 si no aplica.
        Útil para interpretar el neto por ubicación.
        """
        if self.dst_location_id == location_id and self.dst_location_id is not None:
            return +1
        if self.src_location_id == location_id and self.src_location_id is not None:
            return -1
        return 0

    def __str__(self) -> str: 
        s = f"MV#{self.id or 'new'} {self.item_id} "
        if self.src_location_id:
            s += f"{self.src_location_id}→"
        else:
            s += "∅→"
        s += f"{self.dst_location_id or '∅'} qty={self.quantity} [{self.status}]"
        return s