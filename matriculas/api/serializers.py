from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from academico.models.domain import Student
from ..models import Enrollment, EnrollmentMovement, WithdrawalReason
from ..services.validators import norm_date
from ..services import commands as cmd

User = get_user_model()


# ======================================================
# Helpers
# ======================================================
def _student_name(s: Student) -> str:
    return s.full_name if hasattr(s, "full_name") else f"{s.first_name} {s.last_name}".strip()


# ======================================================
# Serializadores de lectura/escritura
# ======================================================
class WithdrawalReasonSerializer(serializers.ModelSerializer):
    class Meta:
        model = WithdrawalReason
        fields = ["id", "code", "label", "is_final", "active"]


class EnrollmentReadSerializer(serializers.ModelSerializer):
    student_name = serializers.SerializerMethodField()
    course_label = serializers.SerializerMethodField()
    period = serializers.PrimaryKeyRelatedField(source="course.period", read_only=True)
    period_label = serializers.CharField(source="course.period.name", read_only=True)
    withdrawal_reason_detail = WithdrawalReasonSerializer(source="withdrawal_reason", read_only=True)

    class Meta:
        model = Enrollment
        fields = [
            "id",
            "student",
            "student_name",
            "course",
            "course_label",
            "period",
            "period_label",
            "start_date",
            "end_date",
            "is_active",
            "withdrawal_reason",
            "withdrawal_reason_detail",
            "notes",
            "created_at",
            "updated_at",
        ]

    def get_student_name(self, obj: Enrollment) -> str:
        return _student_name(obj.student)

    def get_course_label(self, obj: Enrollment) -> str:
        return getattr(obj.course, "label", f"{obj.course.grade} {obj.course.section}")


class EnrollmentWriteSerializer(serializers.ModelSerializer):
    """
    Create/Update directa (no de acciones). Para acciones usa los ActionSerializers.
    """
    class Meta:
        model = Enrollment
        fields = [
            "id",
            "student",
            "course",
            "start_date",
            "end_date",
            "is_active",
            "withdrawal_reason",
            "notes",
        ]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        is_active = attrs.get("is_active", getattr(self.instance, "is_active", True))

        if start and end and end < start:
            raise serializers.ValidationError(_("La fecha de fin no puede ser anterior al inicio."))

        # Evitar más de una activa por estudiante
        student = attrs.get("student", getattr(self.instance, "student", None))
        if student and is_active:
            qs = Enrollment.objects.filter(student=student, is_active=True)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(_("El estudiante ya posee una matrícula activa."))

        return attrs


class EnrollmentMovementSerializer(serializers.ModelSerializer):
    enrollment_student = serializers.SerializerMethodField()
    from_course_label = serializers.SerializerMethodField()
    to_course_label = serializers.SerializerMethodField()
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = EnrollmentMovement
        fields = [
            "id",
            "enrollment",
            "movement_type",
            "happened_at",
            "from_course",
            "from_course_label",
            "to_course",
            "to_course_label",
            "actor",
            "actor_name",
            "notes",
            "created_at",
        ]

    def get_enrollment_student(self, obj):
        return _student_name(obj.enrollment.student) if obj.enrollment_id else None

    def get_from_course_label(self, obj):
        c = obj.from_course
        return getattr(c, "label", f"{c.grade} {c.section}") if c else None

    def get_to_course_label(self, obj):
        c = obj.to_course
        return getattr(c, "label", f"{c.grade} {c.section}") if c else None

    def get_actor_name(self, obj):
        u = obj.actor
        return (u.get_full_name() or u.username) if u else None


# ======================================================
# Serializadores de Acciones (usan services.commands)
# ======================================================
class EnrollActionSerializer(serializers.Serializer):
    student_id = serializers.IntegerField(required=True)
    course_id = serializers.IntegerField(required=True)
    start_date = serializers.DateField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        attrs["start_date"] = norm_date(attrs.get("start_date"))
        return attrs

    def save(self, *, actor=None) -> dict:
        student_id = self.validated_data["student_id"]
        course_id = self.validated_data["course_id"]

        res = cmd.enroll_student(
            student=student_id,
            course=course_id,
            start_date=self.validated_data.get("start_date"),
            actor=actor,
            notes=self.validated_data.get("notes") or "",
        )
        if not res.ok:
            raise serializers.ValidationError(res.detail or "No fue posible matricular.")
        return {"enrollment_id": res.id, "detail": res.detail}


class EndEnrollmentActionSerializer(serializers.Serializer):
    enrollment_id = serializers.IntegerField(required=True)
    end_date = serializers.DateField(required=False)
    reason = serializers.CharField(required=False, allow_blank=True)  # id (int) o code (str)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        attrs["end_date"] = norm_date(attrs.get("end_date"))
        return attrs

    def save(self, *, actor=None) -> dict:
        res = cmd.end_enrollment(
            enrollment=self.validated_data["enrollment_id"],
            end_date=self.validated_data.get("end_date"),
            reason=self.validated_data.get("reason"),
            actor=actor,
            notes=self.validated_data.get("notes") or "",
        )
        if not res.ok:
            raise serializers.ValidationError(res.detail or "No fue posible finalizar.")
        return {"enrollment_id": res.id, "detail": res.detail}


class TransferEnrollmentActionSerializer(serializers.Serializer):
    enrollment_id = serializers.IntegerField(required=True)
    to_course_id = serializers.IntegerField(required=True)
    when = serializers.DateField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        attrs["when"] = norm_date(attrs.get("when"))
        return attrs

    def save(self, *, actor=None) -> dict:
        res = cmd.transfer_enrollment(
            enrollment=self.validated_data["enrollment_id"],
            to_course=self.validated_data["to_course_id"],
            when=self.validated_data.get("when"),
            actor=actor,
            notes=self.validated_data.get("notes") or "",
        )
        if not res.ok:
            raise serializers.ValidationError(res.detail or "No fue posible trasladar.")
        payload = {"new_enrollment_id": res.id, "detail": res.detail}
        if res.extra:
            payload.update(res.extra)
        return payload


class BulkEnrollActionSerializer(serializers.Serializer):
    course_id = serializers.IntegerField(required=True)
    student_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)
    start_date = serializers.DateField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        attrs["start_date"] = norm_date(attrs.get("start_date"))
        return attrs

    def save(self, *, actor=None) -> dict:
        result = cmd.bulk_enroll(
            course=self.validated_data["course_id"],
            student_ids=self.validated_data["student_ids"],
            start_date=self.validated_data.get("start_date"),
            actor=actor,
            notes=self.validated_data.get("notes") or "",
        )
        return result


class BulkEndByCourseActionSerializer(serializers.Serializer):
    course_id = serializers.IntegerField(required=True)
    end_date = serializers.DateField(required=False)
    reason = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        attrs["end_date"] = norm_date(attrs.get("end_date"))
        return attrs

    def save(self, *, actor=None) -> dict:
        result = cmd.bulk_end_by_course(
            course=self.validated_data["course_id"],
            end_date=self.validated_data.get("end_date"),
            reason=self.validated_data.get("reason"),
            actor=actor,
            notes=self.validated_data.get("notes") or "",
        )
        return result


class ClosePeriodEnrollmentsActionSerializer(serializers.Serializer):
    period_id = serializers.IntegerField(required=True)
    end_date = serializers.DateField(required=False)
    reason = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        attrs["end_date"] = norm_date(attrs.get("end_date"))
        return attrs

    def save(self, *, actor=None) -> dict:
        result = cmd.close_period_enrollments(
            period=self.validated_data["period_id"],
            end_date=self.validated_data.get("end_date"),
            reason=self.validated_data.get("reason"),
            actor=actor,
            notes=self.validated_data.get("notes") or "",
        )
        return result
