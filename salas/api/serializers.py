from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from ..models.domain import (
    Space,
    SpaceLayout,
    SpaceEquipment,
    Booking,
    SpaceClosure,
    OccupancyLog,
)
from ..services import commands as cmd
from ..policies import (
    can_manage_spaces,
    can_book_space,
    can_approve_booking,
    can_log_occupancy,
)

User = get_user_model()


# --------------------------
# Helpers
# --------------------------
class CommandError(ValidationError):
    pass


def _ensure_ok(res: cmd.CommandResult):
    if not res.ok:
        raise CommandError(res.detail or "Operación no permitida.")
    return res.data


# ==========================
# Spaces
# ==========================
class SpaceReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Space
        fields = [
            "id",
            "code",
            "name",
            "kind",
            "building",
            "floor",
            "capacity",
            "is_active",
            "features",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class SpaceWriteSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=40)
    name = serializers.CharField(max_length=140)
    kind = serializers.CharField(required=False, default="CLASSROOM")
    building = serializers.CharField(required=False, allow_blank=True, default="")
    floor = serializers.CharField(required=False, allow_blank=True, default="")
    capacity = serializers.IntegerField(required=False, min_value=0, default=0)
    is_active = serializers.BooleanField(required=False, default=True)
    features = serializers.JSONField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_manage_spaces(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar espacios.")
        return _ensure_ok(cmd.create_space(**validated_data))

    def update(self, instance: Space, validated_data):
        request = self.context.get("request")
        if not can_manage_spaces(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar espacios.")
        return _ensure_ok(cmd.update_space(space_id=instance.id, patch=validated_data))


# ==========================
# Space Layouts
# ==========================
class SpaceLayoutReadSerializer(serializers.ModelSerializer):
    space_code = serializers.CharField(source="space.code", read_only=True)

    class Meta:
        model = SpaceLayout
        fields = ["id", "space", "space_code", "code", "name", "seats", "layout_map", "is_default", "created_at", "updated_at"]
        read_only_fields = fields


class SpaceLayoutWriteSerializer(serializers.Serializer):
    space_id = serializers.IntegerField()
    code = serializers.CharField(max_length=40)
    name = serializers.CharField(max_length=140)
    seats = serializers.IntegerField(required=False, min_value=0, default=0)
    layout_map = serializers.JSONField(required=False)
    is_default = serializers.BooleanField(required=False, default=False)

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_manage_spaces(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar layouts.")
        return _ensure_ok(cmd.add_layout(**validated_data))


class SpaceLayoutSetDefaultSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        lay: SpaceLayout = self.context["layout"]
        request = self.context.get("request")
        if not can_manage_spaces(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar layouts.")
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        return _ensure_ok(cmd.set_default_layout(layout_id=lay.id))


# ==========================
# Equipment
# ==========================
class SpaceEquipmentReadSerializer(serializers.ModelSerializer):
    space_code = serializers.CharField(source="space.code", read_only=True)

    class Meta:
        model = SpaceEquipment
        fields = ["id", "space", "space_code", "type", "name", "count", "notes", "created_at", "updated_at"]
        read_only_fields = fields


class SpaceEquipmentWriteSerializer(serializers.Serializer):
    space_id = serializers.IntegerField()
    type = serializers.CharField(max_length=40)
    name = serializers.CharField(required=False, allow_blank=True, default="")
    count = serializers.IntegerField(required=False, min_value=0, default=1)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_manage_spaces(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar equipamiento.")
        return _ensure_ok(cmd.add_equipment(**validated_data))


# ==========================
# Bookings
# ==========================
class BookingReadSerializer(serializers.ModelSerializer):
    space_code = serializers.CharField(source="space.code", read_only=True)
    layout_code = serializers.CharField(source="layout.code", read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = Booking
        fields = [
            "id",
            "space",
            "space_code",
            "title",
            "start_at",
            "end_at",
            "occupant_count",
            "layout",
            "layout_code",
            "purpose",
            "status",
            "created_by",
            "created_by_username",
            "cancel_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class BookingCreateSerializer(serializers.Serializer):
    space_id = serializers.IntegerField()
    title = serializers.CharField(max_length=160)
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()
    occupant_count = serializers.IntegerField(required=False, min_value=0, default=0)
    layout_id = serializers.IntegerField(required=False, allow_null=True)
    purpose = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        space = Space.objects.filter(id=attrs["space_id"], is_deleted=False).first()
        if not space:
            raise ValidationError("Espacio no encontrado.")
        if not can_book_space(user, space):
            raise ValidationError("Sin permiso para reservar este espacio.")
        return attrs

    def create(self, validated_data):
        request = self.context.get("request")
        created_by = getattr(request, "user", None)
        return _ensure_ok(cmd.create_booking(created_by=created_by, **validated_data))


class BookingUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(required=False, allow_blank=True)
    start_at = serializers.DateTimeField(required=False)
    end_at = serializers.DateTimeField(required=False)
    occupant_count = serializers.IntegerField(required=False, min_value=0)
    layout_id = serializers.IntegerField(required=False, allow_null=True)
    purpose = serializers.CharField(required=False, allow_blank=True)

    def update(self, instance: Booking, validated_data):
        return _ensure_ok(cmd.update_booking(booking_id=instance.id, patch=validated_data))


class BookingConfirmSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        bk: Booking = self.context["booking"]
        request = self.context.get("request")
        if not can_approve_booking(getattr(request, "user", None), bk):
            raise ValidationError("Sin permiso para confirmar reservas.")
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        return _ensure_ok(cmd.confirm_booking(booking_id=bk.id))


class BookingCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")

    def save(self, **kwargs):
        bk: Booking = self.context["booking"]
        request = self.context.get("request")
        if not can_approve_booking(getattr(request, "user", None), bk):
            raise ValidationError("Sin permiso para cancelar reservas.")
        return _ensure_ok(cmd.cancel_booking(booking_id=bk.id, reason=self.validated_data.get("reason", "")))


class BookingCompleteSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        bk: Booking = self.context["booking"]
        request = self.context.get("request")
        if not can_approve_booking(getattr(request, "user", None), bk):
            raise ValidationError("Sin permiso para completar reservas.")
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        return _ensure_ok(cmd.complete_booking(booking_id=bk.id))


# ==========================
# Space Closures
# ==========================
class SpaceClosureReadSerializer(serializers.ModelSerializer):
    space_code = serializers.CharField(source="space.code", read_only=True)

    class Meta:
        model = SpaceClosure
        fields = ["id", "space", "space_code", "reason", "starts_at", "ends_at", "created_at", "updated_at", "is_deleted"]
        read_only_fields = fields


class SpaceClosureWriteSerializer(serializers.Serializer):
    space_id = serializers.IntegerField()
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_manage_spaces(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para crear cierres.")
        return _ensure_ok(cmd.create_closure(**validated_data))


class SpaceClosureCancelSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        cl: SpaceClosure = self.context["closure"]
        request = self.context.get("request")
        if not can_manage_spaces(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para cancelar cierres.")
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        return _ensure_ok(cmd.cancel_closure(closure_id=cl.id))


# ==========================
# Occupancy Logs
# ==========================
class OccupancyLogReadSerializer(serializers.ModelSerializer):
    space_code = serializers.CharField(source="space.code", read_only=True)
    booking_title = serializers.CharField(source="booking.title", read_only=True)

    class Meta:
        model = OccupancyLog
        fields = [
            "id",
            "space",
            "space_code",
            "booking",
            "booking_title",
            "start_at",
            "end_at",
            "measured_count",
            "source",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class OccupancyLogWriteSerializer(serializers.Serializer):
    space_id = serializers.IntegerField()
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()
    measured_count = serializers.IntegerField(required=False, min_value=0, default=0)
    booking_id = serializers.IntegerField(required=False, allow_null=True)
    source = serializers.CharField(required=False, allow_blank=True, default="MANUAL")
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_log_occupancy(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para registrar ocupación.")
        return _ensure_ok(cmd.log_occupancy(**validated_data))
