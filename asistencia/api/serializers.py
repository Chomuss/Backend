from __future__ import annotations

from django.utils.timezone import localdate
from rest_framework import serializers

from ..models.domain import (
    AttendanceJustification,
    AttendanceRecord,
    AttendanceSession,
    AttendanceStatus,
    JustificationCategory,
    JustificationStatus,
)
from ..services import validators as V
from ..services import queries as QRY


# ======================================================
# AttendanceSession
# ======================================================
class AttendanceSessionReadSerializer(serializers.ModelSerializer):
    period_name = serializers.CharField(source="period.name", read_only=True)
    course_label = serializers.SerializerMethodField()
    subject_name = serializers.CharField(source="course_subject.subject.name", read_only=True)
    counts = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceSession
        fields = [
            "id",
            "period",
            "period_name",
            "course_subject",
            "course_label",
            "subject_name",
            "date",
            "block_code",
            "start_time",
            "end_time",
            "planned_students",
            "taken_by",
            "is_closed",
            "closed_at",
            "notes",
            "created_at",
            "updated_at",
            "counts",
        ]

    def get_course_label(self, obj):
        c = obj.course_subject.course
        return c.label

    def get_counts(self, obj) -> dict[str, int]:
        return QRY.aggregate_counts_for_session(obj.id)


class AttendanceSessionWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendanceSession
        fields = [
            "id",
            "period",
            "course_subject",
            "date",
            "block_code",
            "start_time",
            "end_time",
            "planned_students",
            "taken_by",
            "notes",
        ]

    def validate(self, attrs: dict) -> dict:
        inst = self.instance
        date_val = attrs.get("date", getattr(inst, "date", localdate()))
        block = attrs.get("block_code", getattr(inst, "block_code", "") or "")
        st = attrs.get("start_time", getattr(inst, "start_time", None))
        et = attrs.get("end_time", getattr(inst, "end_time", None))
        cs = attrs.get("course_subject", getattr(inst, "course_subject", None))
        period = attrs.get("period", getattr(inst, "period", None))

        V.validate_block_or_time(block_code=block, start_time=st, end_time=et)
        if cs and period and cs.course.period_id != getattr(period, "id", None):
            raise serializers.ValidationError("El período debe coincidir con el del Curso–Asignatura.")
        if period:
            V.validate_session_date_within_period(session_date=date_val, period=period)

        # Duplicados
        V.validate_session_duplicate(
            course_subject_id=cs.id if cs else getattr(inst, "course_subject_id", 0),
            session_date=date_val,
            block_code=block,
            start_time=st,
            end_time=et,
            exclude_id=getattr(inst, "id", None),
        )
        return attrs


# ======================================================
# AttendanceRecord
# ======================================================
class AttendanceRecordSerializer(serializers.ModelSerializer):
    session_date = serializers.DateField(source="session.date", read_only=True)
    course_subject = serializers.PrimaryKeyRelatedField(source="session.course_subject", read_only=True)
    student_name = serializers.SerializerMethodField()
    status_label = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceRecord
        fields = [
            "id",
            "session",
            "session_date",
            "course_subject",
            "student",
            "student_name",
            "status",
            "status_label",
            "minutes_late",
            "justification",
            "notes",
            "created_at",
            "updated_at",
        ]

    def get_student_name(self, obj):
        try:
            return obj.student.full_name
        except Exception:
            return str(obj.student_id)

    def get_status_label(self, obj):
        try:
            return AttendanceStatus(obj.status).label
        except Exception:
            return obj.status

    def validate(self, attrs: dict) -> dict:
        status = attrs.get("status", getattr(self.instance, "status", None))
        minutes = attrs.get("minutes_late", getattr(self.instance, "minutes_late", 0))
        just = attrs.get("justification", getattr(self.instance, "justification", None))

        V.validate_valid_status(status)
        V.validate_minutes_for_status(status, minutes)
        V.validate_justification_applicable(status, just)
        return attrs


# ======================================================
# AttendanceJustification
# ======================================================
class AttendanceJustificationSerializer(serializers.ModelSerializer):
    student_name = serializers.SerializerMethodField()
    session_date = serializers.DateField(source="session.date", read_only=True)
    status_label = serializers.SerializerMethodField()
    category_label = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceJustification
        fields = [
            "id",
            "student",
            "student_name",
            "session",
            "session_date",
            "date",
            "category",
            "category_label",
            "reason",
            "evidence",
            "submitted_by",
            "status",
            "status_label",
            "decided_by",
            "decided_at",
            "decision_notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ("decided_by", "decided_at", "status")

    def get_student_name(self, obj):
        try:
            return obj.student.full_name
        except Exception:
            return str(obj.student_id)

    def get_status_label(self, obj):
        try:
            return JustificationStatus(obj.status).label
        except Exception:
            return obj.status

    def get_category_label(self, obj):
        try:
            return JustificationCategory(obj.category).label
        except Exception:
            return obj.category


# ======================================================
# Serializers de ACCIÓN (endpoints específicos)
# ======================================================
class OpenSessionActionSerializer(serializers.Serializer):
    period_id = serializers.IntegerField()
    course_subject_id = serializers.IntegerField()
    date = serializers.DateField()
    block_code = serializers.CharField(required=False, allow_blank=True, default="")
    start_time = serializers.TimeField(required=False, allow_null=True, default=None)
    end_time = serializers.TimeField(required=False, allow_null=True, default=None)
    planned_students = serializers.IntegerField(required=False, min_value=0, default=0)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class CloseSessionActionSerializer(serializers.Serializer):
    session_id = serializers.IntegerField()


class AttendanceEntrySerializer(serializers.Serializer):
    """
    Una entrada de asistencia (para upsert).
    """
    student_id = serializers.IntegerField()
    status = serializers.ChoiceField(choices=AttendanceStatus.choices)
    minutes_late = serializers.IntegerField(required=False, min_value=0, default=0)
    justification_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class BulkUpsertAttendanceSerializer(serializers.Serializer):
    session_id = serializers.IntegerField()
    entries = AttendanceEntrySerializer(many=True)


class CreateJustificationSerializer(serializers.Serializer):
    student_id = serializers.IntegerField()
    date = serializers.DateField()
    session_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    category = serializers.ChoiceField(choices=JustificationCategory.choices, default=JustificationCategory.OTRO)
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    evidence = serializers.FileField(required=False, allow_null=True)


class DecideJustificationSerializer(serializers.Serializer):
    justification_id = serializers.IntegerField()
    decision = serializers.ChoiceField(choices=[("approve", "Aprobar"), ("reject", "Rechazar"), ("annul", "Anular")])
    notes = serializers.CharField(required=False, allow_blank=True, default="")
