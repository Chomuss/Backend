from __future__ import annotations

from django.contrib.auth import get_user_model
from django.apps import apps
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from ..models.domain import Room, BlockDefinition, TimetableEntry, TimetableException, EXC_ACTIONS
from ..services import commands as cmd
from ..services.validators import (
    validate_timetable_payload,
)

User = get_user_model()


# ======================================================
# Helpers
# ======================================================
def _ensure_ok(res: cmd.CommandResult):
    if not res.ok:
        raise ValidationError(res.detail or "Operación no permitida.")
    return res.data


def _resolve_course_subject(cs_id: int):
    """
    Resuelve academico.CourseSubject si existe, o lanza ValidationError.
    """
    try:
        CourseSubject = apps.get_model("academico", "CourseSubject")
    except Exception:
        raise ValidationError("CourseSubject no disponible en esta instalación.")
    obj = CourseSubject.objects.filter(id=cs_id).select_related("course").first()
    if not obj:
        raise ValidationError("CourseSubject no encontrado.")
    return obj


def _resolve_block(block_id: int) -> BlockDefinition:
    try:
        return BlockDefinition.objects.get(id=block_id)
    except BlockDefinition.DoesNotExist:
        raise ValidationError("Bloque no encontrado.")


# ======================================================
# ROOM
# ======================================================
class RoomReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Room
        fields = ["id", "code", "name", "capacity", "features", "is_active", "notes", "created_at", "updated_at"]
        read_only_fields = fields


class RoomWriteSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    capacity = serializers.IntegerField(required=False, min_value=0, default=0)
    features = serializers.JSONField(required=False)
    is_active = serializers.BooleanField(required=False, default=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def create(self, validated_data):
        return _ensure_ok(cmd.upsert_room(**validated_data))

    def update(self, instance: Room, validated_data):
        payload = {"code": instance.code, **validated_data}
        obj = _ensure_ok(cmd.upsert_room(**payload))
        return obj


# ======================================================
# BLOCK
# ======================================================
class BlockReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = BlockDefinition
        fields = ["id", "code", "start_time", "end_time", "minutes", "is_active", "notes", "created_at", "updated_at"]
        read_only_fields = fields


class BlockCreateSerializer(serializers.Serializer):
    code = serializers.CharField()
    start_time = serializers.TimeField()
    end_time = serializers.TimeField()
    minutes = serializers.IntegerField(required=False, allow_null=True)
    is_active = serializers.BooleanField(required=False, default=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def create(self, validated_data):
        return _ensure_ok(cmd.create_block(**validated_data))


class BlockUpdateSerializer(serializers.Serializer):
    start_time = serializers.TimeField(required=False)
    end_time = serializers.TimeField(required=False)
    minutes = serializers.IntegerField(required=False, allow_null=True)
    is_active = serializers.BooleanField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True)

    def update(self, instance: BlockDefinition, validated_data):
        return _ensure_ok(cmd.update_block(block_id=instance.id, **validated_data))


# ======================================================
# TIMETABLE ENTRY
# ======================================================
class TimetableEntryReadSerializer(serializers.ModelSerializer):
    period_id = serializers.IntegerField()
    course_subject_label = serializers.SerializerMethodField()
    teacher_username = serializers.CharField(source="teacher.username", read_only=True)
    room_code = serializers.CharField(source="room.code", read_only=True)
    block_code = serializers.CharField(source="block.code", read_only=True)
    start_time = serializers.TimeField(source="block.start_time", read_only=True)
    end_time = serializers.TimeField(source="block.end_time", read_only=True)

    class Meta:
        model = TimetableEntry
        fields = [
            "id",
            "period_id",
            "course_subject_id",
            "course_subject_label",
            "teacher_id",
            "teacher_username",
            "room_id",
            "room_code",
            "block_id",
            "block_code",
            "start_time",
            "end_time",
            "day_of_week",
            "color",
            "notes",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_course_subject_label(self, obj):
        try:
            return f"{obj.course_subject.course.label} · {obj.course_subject.subject.name}"
        except Exception:
            return str(obj.course_subject_id)


class TimetableEntryCreateSerializer(serializers.Serializer):
    period_id = serializers.IntegerField()
    course_subject_id = serializers.IntegerField()
    day_of_week = serializers.IntegerField(min_value=1, max_value=7)
    block_id = serializers.IntegerField()
    room_id = serializers.IntegerField(required=False, allow_null=True)
    teacher_id = serializers.IntegerField(required=False, allow_null=True)
    color = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        cs = _resolve_course_subject(attrs["course_subject_id"])
        block = _resolve_block(attrs["block_id"])
        v = validate_timetable_payload(
            period_id=attrs["period_id"],
            course_subject=cs,
            day_of_week=attrs["day_of_week"],
            block=block,
            teacher_id=attrs.get("teacher_id"),
            room_id=attrs.get("room_id"),
        )
        if not v.ok:
            raise ValidationError(v.detail)
        return attrs

    def create(self, validated_data):
        cs = _resolve_course_subject(validated_data["course_subject_id"])
        block = _resolve_block(validated_data["block_id"])
        res = cmd.create_entry(
            period_id=validated_data["period_id"],
            course_subject=cs,
            day_of_week=validated_data["day_of_week"],
            block=block,
            room_id=validated_data.get("room_id"),
            teacher_id=validated_data.get("teacher_id"),
            color=validated_data.get("color", ""),
            notes=validated_data.get("notes", ""),
        )
        return _ensure_ok(res)


class TimetableEntryUpdateSerializer(serializers.Serializer):
    period_id = serializers.IntegerField(required=False)
    course_subject_id = serializers.IntegerField(required=False)
    day_of_week = serializers.IntegerField(required=False, min_value=1, max_value=7)
    block_id = serializers.IntegerField(required=False)
    room_id = serializers.IntegerField(required=False, allow_null=True)
    teacher_id = serializers.IntegerField(required=False, allow_null=True)
    color = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)

    def update(self, instance: TimetableEntry, validated_data):
        patch = dict(validated_data)
        if "course_subject_id" in patch:
            patch["course_subject"] = _resolve_course_subject(patch.pop("course_subject_id"))
        if "block_id" in patch:
            patch["block"] = _resolve_block(patch.pop("block_id"))
        res = cmd.update_entry(entry_id=instance.id, **patch)
        return _ensure_ok(res)


# ======================================================
# EXCEPTIONS
# ======================================================
class ScheduleExceptionReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = TimetableException
        fields = [
            "id",
            "timetable_id",
            "date",
            "action",
            "reason",
            "new_block_id",
            "new_room_id",
            "substitute_teacher_id",
            "created_at",
        ]
        read_only_fields = fields


class ScheduleExceptionCreateSerializer(serializers.Serializer):
    entry_id = serializers.IntegerField()
    date = serializers.DateField()
    action = serializers.ChoiceField(choices=[(x, x) for x in EXC_ACTIONS])
    reason = serializers.CharField(required=False, allow_blank=True)
    new_block_id = serializers.IntegerField(required=False, allow_null=True)
    new_room_id = serializers.IntegerField(required=False, allow_null=True)
    substitute_teacher_id = serializers.IntegerField(required=False, allow_null=True)

    def validate(self, attrs):
        act = attrs["action"]
        if act == "MOVE" and not attrs.get("new_block_id"):
            raise ValidationError("Para MOVE debe indicar new_block_id.")
        if act == "ROOM" and not attrs.get("new_room_id"):
            raise ValidationError("Para ROOM debe indicar new_room_id.")
        if act == "SUBSTITUTE" and not attrs.get("substitute_teacher_id"):
            raise ValidationError("Para SUBSTITUTE debe indicar substitute_teacher_id.")
        return attrs

    def create(self, validated_data):
        res = cmd.apply_exception(**validated_data)
        return _ensure_ok(res)
