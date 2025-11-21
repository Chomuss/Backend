from __future__ import annotations

from typing import Any, Iterable, TYPE_CHECKING, Type, cast

from django.contrib.auth import get_user_model
from rest_framework import serializers

from ..models.domain import (
    AcademicCalendarEvent,
    AcademicPeriod,
    Course,
    CourseSubject,
    Grade,
    Student,
    Subject,
    SubjectArea,
    TeacherAssignment,
    TeacherRole,
)
from ..services import commands as acad_cmd 
# =========================
# Helpers
# =========================
def parse_course_nk(nk: str) -> dict[str, Any]:
    """
    course_nk formato: "PERIODO|GRADE|SECTION"
    - PERIODO: id (num) o name (str)
    - GRADE: entero 0..13
    - SECTION: ej. A/B/…
    """
    try:
        period_key, grade_str, section = nk.split("|")
        grade = int(grade_str)
    except Exception:
        raise serializers.ValidationError(
            "Formato inválido de course_nk. Use 'PERIODO|GRADE|SECTION', ej.: '2025|10|B'."
        )

    period_obj = AcademicPeriod.objects.filter(name=period_key).first()
    if not period_obj and period_key.isdigit():
        period_obj = AcademicPeriod.objects.filter(id=int(period_key)).first()
    if not period_obj:
        raise serializers.ValidationError("Período no encontrado (use ID o name).")

    return {"period": period_obj, "grade": grade, "section": section.upper()}


def _resolve_course_by_nk(nk: str) -> Course:
    resolved = parse_course_nk(nk)
    c = Course.objects.filter(
        period=resolved["period"], grade=resolved["grade"], section=resolved["section"]
    ).first()
    if not c:
        raise serializers.ValidationError("Curso no encontrado para el course_nk proporcionado.")
    return c


def _resolve_subject_by_code(code: str) -> Subject:
    s = Subject.objects.filter(code=code).first()
    if not s:
        raise serializers.ValidationError("Asignatura no encontrada para el subject_code.")
    return s


# =========================
# AcademicPeriod
# =========================
class AcademicPeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicPeriod
        fields = "__all__"

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        is_active = attrs.get("is_active", getattr(self.instance, "is_active", False))
        if end and start and end < start:
            raise serializers.ValidationError(
                "La fecha fin no puede ser anterior a la fecha inicio."
            )
        if is_active:
            qs = AcademicPeriod.objects.active()
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError("Ya existe otro período activo.")
        return attrs


# =========================
# Subject
# =========================
class SubjectSerializer(serializers.ModelSerializer):
    area_label = serializers.SerializerMethodField()

    class Meta:
        model = Subject
        fields = [
            "id",
            "code",
            "name",
            "short_name",
            "area",
            "area_label",
            "is_elective",
            "active",
            "created_at",
            "updated_at",
        ]

    def get_area_label(self, obj):
        return SubjectArea(obj.area).label


# =========================
# Course (Read / Write)
# =========================
class CourseReadSerializer(serializers.ModelSerializer):
    period_label = serializers.CharField(source="period.name", read_only=True)
    grade_label = serializers.SerializerMethodField()
    label = serializers.CharField(read_only=True)

    class Meta:
        model = Course
        fields = [
            "id",
            "period",
            "period_label",
            "grade",
            "grade_label",
            "section",
            "alias",
            "capacity",
            "homeroom_teacher",
            "is_active",
            "label",
            "created_at",
            "updated_at",
        ]

    def get_grade_label(self, obj):
        try:
            return Grade(obj.grade).label
        except Exception:
            return str(obj.grade)


class CourseWriteSerializer(serializers.ModelSerializer):
    course_nk = serializers.CharField(required=False, write_only=True)

    class Meta:
        model = Course
        fields = [
            "id",
            "period",
            "grade",
            "section",
            "alias",
            "capacity",
            "homeroom_teacher",
            "is_active",
            "course_nk",
        ]

    def validate(self, attrs):
        nk = attrs.pop("course_nk", None)
        if nk:
            attrs.update(parse_course_nk(nk))

        period = attrs.get("period", getattr(self.instance, "period", None))
        grade = attrs.get("grade", getattr(self.instance, "grade", None))
        section = (attrs.get("section", getattr(self.instance, "section", "")) or "").upper()
        if period and grade is not None and section:
            qs = Course.objects.filter(period=period, grade=grade, section=section)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    "Ya existe un curso con ese Periodo/Nivel/Sección."
                )
        return attrs


# =========================
# CourseSubject (Read / Write)
# =========================
class CourseSubjectReadSerializer(serializers.ModelSerializer):
    course_label = serializers.CharField(source="course.label", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    period = serializers.PrimaryKeyRelatedField(source="course.period", read_only=True)
    period_label = serializers.CharField(source="course.period.name", read_only=True)

    class Meta:
        model = CourseSubject
        fields = [
            "id",
            "course",
            "course_label",
            "subject",
            "subject_name",
            "teacher",
            "weekly_hours",
            "is_elective",
            "active",
            "period",
            "period_label",
            "created_at",
            "updated_at",
        ]


class CourseSubjectWriteSerializer(serializers.ModelSerializer):
    subject_code = serializers.CharField(required=False, write_only=True)
    course_nk = serializers.CharField(required=False, write_only=True)

    class Meta:
        model = CourseSubject
        fields = [
            "id",
            "course",
            "course_nk",
            "subject",
            "subject_code",
            "teacher",
            "weekly_hours",
            "is_elective",
            "active",
        ]

    def validate(self, attrs):
        nk = attrs.pop("course_nk", None)
        if nk and not attrs.get("course"):
            attrs["course"] = _resolve_course_by_nk(nk)

        subject_code = attrs.pop("subject_code", None)
        if subject_code and not attrs.get("subject"):
            attrs["subject"] = _resolve_subject_by_code(subject_code)

        course = attrs.get("course", getattr(self.instance, "course", None))
        subject = attrs.get("subject", getattr(self.instance, "subject", None))
        if not course or not subject:
            raise serializers.ValidationError(
                "Debe especificar 'course' y 'subject' (o 'course_nk' / 'subject_code')."
            )

        if not course.is_active:
            raise serializers.ValidationError(
                "El curso está inactivo; no se puede asignar asignaturas."
            )
        if not subject.active:
            raise serializers.ValidationError("La asignatura está inactiva; no se puede asignar.")

        qs = CourseSubject.objects.filter(course=course, subject=subject)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe esta asignatura en el curso indicado.")

        wh = attrs.get("weekly_hours", getattr(self.instance, "weekly_hours", None))
        if wh is not None and (wh < 1 or wh > 20):
            raise serializers.ValidationError("Horas semanales deben estar entre 1 y 20.")
        return attrs


# =========================
# TeacherAssignment
# =========================
class TeacherAssignmentSerializer(serializers.ModelSerializer):
    course = serializers.PrimaryKeyRelatedField(source="course_subject.course", read_only=True)
    subject = serializers.PrimaryKeyRelatedField(source="course_subject.subject", read_only=True)
    is_active = serializers.SerializerMethodField()

    class Meta:
        model = TeacherAssignment
        fields = [
            "id",
            "course_subject",
            "course",
            "subject",
            "teacher",
            "role",
            "start_date",
            "end_date",
            "is_active",
            "created_at",
            "updated_at",
        ]

    def get_is_active(self, obj):
        return obj.is_active

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if end and start and end < start:
            raise serializers.ValidationError("La fecha de fin no puede ser anterior al inicio.")
        return attrs


# =========================
# Academic Calendar
# =========================
class AcademicCalendarEventSerializer(serializers.ModelSerializer):
    period_label = serializers.CharField(source="period.name", read_only=True)

    class Meta:
        model = AcademicCalendarEvent
        fields = [
            "id",
            "period",
            "period_label",
            "title",
            "event_type",
            "start",
            "end",
            "location",
            "notes",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        start = attrs.get("start", getattr(self.instance, "start", None))
        end = attrs.get("end", getattr(self.instance, "end", None))
        if end and start and end < start:
            raise serializers.ValidationError(
                "La fecha/hora de fin no puede ser anterior al inicio."
            )
        return attrs


# =========================
# Students
# =========================
class StudentSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    guardian_names = serializers.SerializerMethodField()
    current_course = serializers.SerializerMethodField()
    current_course_label = serializers.SerializerMethodField()
    guardians = serializers.PrimaryKeyRelatedField(
        many=True, required=False, queryset=get_user_model().objects.all()
    )

    class Meta:
        model = Student
        fields = [
            "id",
            "rut",
            "first_name",
            "last_name",
            "middle_name",
            "birth_date",
            "gender",
            "email",
            "phone",
            "address",
            "guardians",
            "guardian_names",
            "is_active",
            "full_name",
            "current_course",
            "current_course_label",
            "created_at",
            "updated_at",
        ]

    def get_guardian_names(self, obj: Student) -> list[str]:
        return [(u.get_full_name() or u.username) for u in obj.guardians.all()]

    def get_current_course(self, obj: Student) -> int | None:
        course = obj.current_course
        return course.id if course else None

    def get_current_course_label(self, obj: Student) -> str | None:
        course = obj.current_course
        return course.label if course else None


# ======================================================
# === Serializers de ACCIONES (en academico) ===========
#     (¡OJO! Enroll/Unenroll se mueven a `matriculas`)
# ======================================================
class AssignTeacherActionSerializer(serializers.Serializer):
    """
    Asignar docente a uno o varios CourseSubject.
    Admite:
      - course_subjects: lista de IDs, o
      - (course / course_nk) + (subject / subject_code)
    """
    teacher = serializers.PrimaryKeyRelatedField(queryset=get_user_model().objects.all())
    role = serializers.ChoiceField(choices=TeacherRole.choices, default=TeacherRole.TITULAR)
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)

    # alternativas de destino
    course_subjects = serializers.ListField(
        child=serializers.IntegerField(), required=False, allow_empty=False
    )
    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.all(), required=False)
    course_nk = serializers.CharField(required=False)
    subject = serializers.PrimaryKeyRelatedField(queryset=Subject.objects.all(), required=False)
    subject_code = serializers.CharField(required=False)

    def validate(self, attrs):
        explicit_list = attrs.get("course_subjects")
        course = attrs.get("course")
        subject = attrs.get("subject")

        # Resolver combinaciones
        if not explicit_list:
            if not course and attrs.get("course_nk"):
                course = attrs["course"] = _resolve_course_by_nk(attrs["course_nk"])
            if not subject and attrs.get("subject_code"):
                subject = attrs["subject"] = _resolve_subject_by_code(attrs["subject_code"])

            if not (course and subject):
                raise serializers.ValidationError(
                    "Debe indicar 'course_subjects' o bien 'course/course_nk' + 'subject/subject_code'."
                )

            cs = CourseSubject.objects.filter(course=course, subject=subject).values_list("id", flat=True)
            if not cs:
                raise serializers.ValidationError("No existe CourseSubject para ese curso/asignatura.")
            attrs["course_subjects"] = list(cs)

        return attrs

    def create(self, validated_data):
        cs_ids: Iterable[int] = validated_data["course_subjects"]
        teacher = validated_data["teacher"]
        role = validated_data.get("role", TeacherRole.TITULAR)
        start_date = validated_data.get("start_date")
        end_date = validated_data.get("end_date")

        results = []
        for cs_id in cs_ids:
            results.append(
                acad_cmd.assign_teacher(
                    course_subject_id=cs_id,
                    teacher_id=teacher.id,
                    role=role,
                    start_date=start_date,
                    end_date=end_date,
                    replace_responsible=True,
                )
            )
        return results


class RolloverActionSerializer(serializers.Serializer):
    """
    Rollover de estructura académica de un período a otro.
    """
    source_period = serializers.PrimaryKeyRelatedField(queryset=AcademicPeriod.objects.all())
    to_name = serializers.CharField()
    to_start_date = serializers.DateField()
    to_end_date = serializers.DateField()
    copy_courses = serializers.BooleanField(required=False, default=True)
    copy_course_subjects = serializers.BooleanField(required=False, default=True)
    carry_teachers = serializers.BooleanField(required=False, default=False)

    def create(self, validated_data):
        return acad_cmd.rollover_period(**validated_data)
