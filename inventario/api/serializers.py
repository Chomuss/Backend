from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from ..models.domain import (
    ItemCategory,
    Item,
    Location,
    StockMove,
    Reservation,
    InventoryCount,
    InventoryCountLine,
)
from ..services import commands as cmd
from ..policies import (
    can_manage_catalog,
    can_move_stock,
    can_adjust_inventory,
    can_manage_reservations,
)


# --------------------------
# Helpers
# --------------------------
class CommandError(ValidationError):
    pass


def _ensure_ok(res: cmd.CommandResult):
    if not res.ok:
        raise CommandError(res.detail or "Operación no permitida.")
    return res.data


# ======================================================
# Catálogo
# ======================================================
class ItemCategoryReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemCategory
        fields = ["id", "code", "name", "parent", "path", "is_active", "created_at", "updated_at"]
        read_only_fields = fields


class ItemCategoryWriteSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=40)
    name = serializers.CharField(max_length=120)
    parent_id = serializers.IntegerField(required=False, allow_null=True)
    is_active = serializers.BooleanField(required=False, default=True)

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_manage_catalog(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar catálogo.")
        cat = ItemCategory.objects.filter(code=validated_data["code"]).first()
        if cat:
            for k, v in validated_data.items():
                if k == "parent_id":
                    setattr(cat, "parent_id", v)
                else:
                    setattr(cat, k, v)
            cat.save()
            return cat
        return ItemCategory.objects.create(
            code=validated_data["code"],
            name=validated_data["name"],
            parent_id=validated_data.get("parent_id"),
            is_active=validated_data.get("is_active", True),
            path="", 
        )

    def update(self, instance: ItemCategory, validated_data):
        request = self.context.get("request")
        if not can_manage_catalog(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar catálogo.")
        for k, v in validated_data.items():
            if k == "parent_id":
                setattr(instance, "parent_id", v)
            else:
                setattr(instance, k, v)
        instance.save()
        return instance


class ItemReadSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    default_location_code = serializers.CharField(source="default_location.code", read_only=True)

    class Meta:
        model = Item
        fields = [
            "id", "sku", "name", "uom", "status",
            "category", "category_name",
            "reorder_point", "min_stock",
            "track_lot", "track_expiry",
            "default_location", "default_location_code",
            "created_at", "updated_at",
        ]
        read_only_fields = fields


class ItemWriteSerializer(serializers.Serializer):
    sku = serializers.CharField(max_length=64)
    name = serializers.CharField(max_length=140)
    uom = serializers.CharField(required=False, default="UNIT")
    status = serializers.CharField(required=False, default="ACTIVE")
    category_id = serializers.IntegerField(required=False, allow_null=True)
    reorder_point = serializers.DecimalField(required=False, max_digits=12, decimal_places=3, default=Decimal("0"))
    min_stock = serializers.DecimalField(required=False, max_digits=12, decimal_places=3, default=Decimal("0"))
    track_lot = serializers.BooleanField(required=False, default=False)
    track_expiry = serializers.BooleanField(required=False, default=False)
    default_location_id = serializers.IntegerField(required=False, allow_null=True)

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_manage_catalog(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar catálogo.")
        return _ensure_ok(cmd.upsert_item(**validated_data))

    def update(self, instance: Item, validated_data):
        request = self.context.get("request")
        if not can_manage_catalog(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar catálogo.")
        payload = {"sku": instance.sku, **validated_data}
        return _ensure_ok(cmd.upsert_item(**payload))


class LocationReadSerializer(serializers.ModelSerializer):
    parent_code = serializers.CharField(source="parent.code", read_only=True)

    class Meta:
        model = Location
        fields = ["id", "code", "name", "kind", "parent", "parent_code", "path", "is_active", "created_at", "updated_at"]
        read_only_fields = fields


class LocationWriteSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=40)
    name = serializers.CharField(max_length=140)
    kind = serializers.CharField(required=False, default="WAREHOUSE")
    parent_id = serializers.IntegerField(required=False, allow_null=True)

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_manage_catalog(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar catálogo.")
        return _ensure_ok(cmd.upsert_location(**validated_data))

    def update(self, instance: Location, validated_data):
        request = self.context.get("request")
        if not can_manage_catalog(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar catálogo.")
        payload = {"code": instance.code, **validated_data}
        return _ensure_ok(cmd.upsert_location(**payload))


# ======================================================
# Movimientos
# ======================================================
class StockMoveReadSerializer(serializers.ModelSerializer):
    item_sku = serializers.CharField(source="item.sku", read_only=True)
    from_location_code = serializers.CharField(source="from_location.code", read_only=True)
    to_location_code = serializers.CharField(source="to_location.code", read_only=True)

    class Meta:
        model = StockMove
        fields = [
            "id", "type", "status",
            "item", "item_sku",
            "quantity",
            "from_location", "from_location_code",
            "to_location", "to_location_code",
            "batch_code", "reference", "note",
            "created_at", "updated_at", "done_at",
        ]
        read_only_fields = fields


class StockMoveCreateSerializer(serializers.Serializer):
    type = serializers.CharField()
    item_id = serializers.IntegerField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    from_location_id = serializers.IntegerField(required=False, allow_null=True)
    to_location_id = serializers.IntegerField(required=False, allow_null=True)
    batch_code = serializers.CharField(required=False, allow_blank=True, default="")
    reference = serializers.CharField(required=False, allow_blank=True, default="")
    note = serializers.CharField(required=False, allow_blank=True, default="")

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_move_stock(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para crear movimientos.")
        return _ensure_ok(
            cmd.create_move(
                actor=getattr(request, "user", None),
                **validated_data,
            )
        )


class StockMoveConfirmSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        mv: StockMove = self.context["move"]
        request = self.context.get("request")
        if not can_move_stock(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para confirmar movimientos.")
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        return _ensure_ok(cmd.confirm_move(move_id=mv.id))


class StockMoveCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")

    def save(self, **kwargs):
        mv: StockMove = self.context["move"]
        request = self.context.get("request")
        if not can_move_stock(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para cancelar movimientos.")
        return _ensure_ok(cmd.cancel_move(move_id=mv.id, reason=self.validated_data.get("reason", "")))


class StockMoveCompleteSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        mv: StockMove = self.context["move"]
        request = self.context.get("request")
        if not can_move_stock(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para completar movimientos.")
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        return _ensure_ok(cmd.complete_move(move_id=mv.id))


# ======================================================
# Reservas
# ======================================================
class ReservationReadSerializer(serializers.ModelSerializer):
    item_sku = serializers.CharField(source="item.sku", read_only=True)
    location_code = serializers.CharField(source="location.code", read_only=True)

    class Meta:
        model = Reservation
        fields = [
            "id", "status",
            "item", "item_sku",
            "location", "location_code",
            "quantity",
            "target_ct", "target_id",
            "reference",
            "expires_at", "fulfilled_at",
            "created_at", "updated_at",
        ]
        read_only_fields = fields


class ReservationCreateSerializer(serializers.Serializer):
    item_id = serializers.IntegerField()
    location_id = serializers.IntegerField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    target_ct_id = serializers.IntegerField(required=False, allow_null=True)
    target_id = serializers.IntegerField(required=False, allow_null=True)
    reference = serializers.CharField(required=False, allow_blank=True, default="")
    expires_at = serializers.DateTimeField(required=False, allow_null=True)

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_manage_reservations(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para crear reservas.")
        return _ensure_ok(cmd.create_reservation(**validated_data))


class ReservationCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")

    def save(self, **kwargs):
        r: Reservation = self.context["reservation"]
        request = self.context.get("request")
        if not can_manage_reservations(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para cancelar reservas.")
        return _ensure_ok(cmd.cancel_reservation(reservation_id=r.id, reason=self.validated_data.get("reason", "")))


class ReservationFulfillSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        r: Reservation = self.context["reservation"]
        request = self.context.get("request")
        if not can_manage_reservations(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para despachar reservas.")
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        return _ensure_ok(cmd.fulfill_reservation(reservation_id=r.id))


# ======================================================
# Conteos
# ======================================================
class InventoryCountReadSerializer(serializers.ModelSerializer):
    location_code = serializers.CharField(source="location.code", read_only=True)
    lines = serializers.SerializerMethodField()

    class Meta:
        model = InventoryCount
        fields = [
            "id", "location", "location_code",
            "status", "scheduled_at", "closed_at", "note",
            "created_at", "updated_at",
            "lines",
        ]
        read_only_fields = fields

    def get_lines(self, obj: InventoryCount):
        qs = obj.lines.select_related("item")
        return InventoryCountLineReadSerializer(qs, many=True).data


class InventoryCountCreateSerializer(serializers.Serializer):
    location_id = serializers.IntegerField()
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, default="")

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_adjust_inventory(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para abrir conteos.")
        return _ensure_ok(cmd.open_count(**validated_data))


class InventoryCountLineReadSerializer(serializers.ModelSerializer):
    item_sku = serializers.CharField(source="item.sku", read_only=True)

    class Meta:
        model = InventoryCountLine
        fields = ["id", "count", "item", "item_sku", "system_qty", "counted_qty", "diff_qty", "created_at", "updated_at"]
        read_only_fields = fields


class InventoryCountAddLineSerializer(serializers.Serializer):
    item_id = serializers.IntegerField()
    system_qty = serializers.DecimalField(max_digits=12, decimal_places=3)
    counted_qty = serializers.DecimalField(max_digits=12, decimal_places=3)

    def save(self, **kwargs):
        c: InventoryCount = self.context["count"]
        request = self.context.get("request")
        if not can_adjust_inventory(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para registrar líneas de conteo.")
        return _ensure_ok(
            cmd.add_count_line(
                count_id=c.id,
                item_id=self.validated_data["item_id"],
                system_qty=self.validated_data["system_qty"],
                counted_qty=self.validated_data["counted_qty"],
            )
        )


class InventoryCountCloseSerializer(serializers.Serializer):
    apply_adjustments = serializers.BooleanField(required=False, default=True)

    def save(self, **kwargs):
        c: InventoryCount = self.context["count"]
        request = self.context.get("request")
        if not can_adjust_inventory(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para cerrar conteos.")
        return _ensure_ok(
            cmd.close_count(count_id=c.id, apply_adjustments=self.validated_data.get("apply_adjustments", True))
        )

