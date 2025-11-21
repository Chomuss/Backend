# apps/academico/schemas.py
from __future__ import annotations

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers

from .api.serializers import (
    AcademicCalendarEventSerializer,
    AcademicPeriodSerializer,
)

# ==========
# Helpers
# ==========
def _bool_param(name: str, description: str):
    return OpenApiParameter(
        name=name,
        type=OpenApiTypes.BOOL,
        location=OpenApiParameter.QUERY,
        description=description,
        required=False,
    )

def _str_param(name: str, description: str):
    return OpenApiParameter(
        name=name,
        type=OpenApiTypes.STR,
        location=OpenApiParameter.QUERY,
        description=description,
        required=False,
    )

def _dt_param(name: str, description: str):
    return OpenApiParameter(
        name=name,
        type=OpenApiTypes.DATETIME,
        location=OpenApiParameter.QUERY,
        description=description,
        required=False,
    )

# =========================
# AcademicPeriod actions
# =========================
schema_activate_period_ok = extend_schema(
    summary="Activar período",
    description="Activa este período y desactiva los demás.",
    responses={
        200: inline_serializer(
            name="ActivatePeriodResponse",
            fields={
                "status": serializers.CharField(),
                "id": serializers.IntegerField(),
            },
        )
    },
)

schema_rollover_ok = extend_schema(
    summary="Rollover de estructura académica",
    description=(
        "Clona cursos y asignaturas (sin matrículas) desde el período fuente "
        "hacia un **target_name**. Opcionalmente copia profesor jefe y docentes."
    ),
    request=inline_serializer(
        name="RolloverRequest",
        fields={
            "target_name": serializers.CharField(),
            "copy_homerooms": serializers.BooleanField(required=False, default=True),
            "copy_teachers": serializers.BooleanField(required=False, default=True),
            "only_active": serializers.BooleanField(required=False, default=True),
        },
    ),
    responses={
        201: inline_serializer(
            name="RolloverResponse",
            fields={"ok": serializers.BooleanField(), "target": AcademicPeriodSerializer()},
        )
    },
    examples=[
        OpenApiExample(
            "Rollover 2025 → 2026",
            value={"target_name": "2026", "copy_homerooms": True, "copy_teachers": False},
        )
    ],
)

# =========================
# Course utilities
# =========================
schema_course_roster_ok = extend_schema(
    summary="Roster (matrícula activa del curso)",
    description="Devuelve estudiantes con **Enrollment.is_active=True** (solo lectura).",
    responses={
        200: inline_serializer(
            name="RosterItem",
            many=True,
            fields={
                "enrollment_id": serializers.IntegerField(),
                "student_id": serializers.IntegerField(),
                "student_name": serializers.CharField(),
                "rut": serializers.CharField(allow_null=True, required=False),
                "start_date": serializers.DateField(),
            },
        )
    },
)

schema_export_csv = extend_schema(
    summary="Exportar CSV",
    description="Exporta recursos filtrados a CSV. **Respuesta**: archivo CSV.",
    responses={200: OpenApiResponse(description="CSV generado")},
)

# =========================
# CourseSubject actions
# =========================
schema_course_subject_bulk_upsert = extend_schema(
    summary="Carga/actualización masiva de CourseSubject",
    description=(
        "Crea o actualiza **course-subjects** desde una lista. "
        "Acepta `course`/`subject` o `course_nk`/`subject_code`."
    ),
    request=inline_serializer(
        name="CourseSubjectBulkUpsertItem",
        many=True,
        fields={
            "course": serializers.IntegerField(required=False),
            "course_nk": serializers.CharField(required=False),
            "subject": serializers.IntegerField(required=False),
            "subject_code": serializers.CharField(required=False),
            "weekly_hours": serializers.IntegerField(required=False),
            "is_elective": serializers.BooleanField(required=False),
            "active": serializers.BooleanField(required=False),
        },
    ),
    responses={
        200: inline_serializer(
            name="BulkUpsertResponse",
            fields={
                "ok_ids": serializers.ListField(child=serializers.IntegerField()),
                "errors": serializers.ListField(
                    child=inline_serializer(
                        name="BulkUpsertError",
                        fields={
                            "index": serializers.IntegerField(),
                            "errors": serializers.JSONField(),
                        },
                    )
                ),
            },
        )
    },
)

schema_assign_teacher_ok = extend_schema(
    summary="Asignar docente",
    request=inline_serializer(
        name="AssignTeacherRequest",
        fields={"teacher_id": serializers.IntegerField()},
    ),
    responses={
        200: inline_serializer(
            name="AssignTeacherResponse",
            fields={
                "ok": serializers.BooleanField(),
                "course_subject_id": serializers.IntegerField(),
                "teacher_id": serializers.IntegerField(),
            },
        )
    },
)

schema_bulk_assign_teacher_ok = extend_schema(
    summary="Asignar docente en lote",
    request=inline_serializer(
        name="BulkAssignTeacherRequest",
        fields={
            "teacher_id": serializers.IntegerField(),
            "course_subject_ids": serializers.ListField(child=serializers.IntegerField()),
        },
    ),
    responses={
        200: inline_serializer(
            name="BulkAssignTeacherResponse",
            fields={
                "updated_ids": serializers.ListField(child=serializers.IntegerField()),
                "errors": serializers.ListField(
                    child=inline_serializer(
                        name="BulkAssignTeacherError",
                        fields={
                            "course_subject_id": serializers.IntegerField(),
                            "error": serializers.CharField(),
                        },
                    )
                ),
            },
        )
    },
)

# =========================
# TeacherAssignment actions
# =========================
schema_ta_end_ok = extend_schema(
    summary="Terminar asignación docente",
    request=inline_serializer(
        name="EndAssignmentRequest",
        fields={"end_date": serializers.DateField(required=False)},
    ),
    responses={
        200: inline_serializer(
            name="EndAssignmentResponse",
            fields={
                "ok": serializers.BooleanField(),
                "id": serializers.IntegerField(),
                "end_date": serializers.DateField(),
            },
        )
    },
)

# =========================
# AcademicCalendar helpers
# =========================
schema_calendar_between = extend_schema(
    summary="Eventos entre fechas",
    description="Lista eventos que **intersectan** el rango `[start, end]`.",
    parameters=[
        _dt_param("start", "Fecha/hora ISO 8601 inicio (inclusive)"),
        _dt_param("end", "Fecha/hora ISO 8601 fin (inclusive)"),
        _str_param("period", "ID o nombre de período (opcional)"),
    ],
    responses={200: AcademicCalendarEventSerializer(many=True)},
)

# =========================
# Student helpers
# =========================
schema_students_suggest = extend_schema(
    summary="Sugerencias de estudiantes (autocompletado)",
    parameters=[
        _str_param("q", "Texto de búsqueda"),
        OpenApiParameter(
            "limit",
            OpenApiTypes.INT,
            OpenApiParameter.QUERY,
            required=False,
            description="Límite (1–50)",
        ),
    ],
    responses={
        200: inline_serializer(
            name="StudentSuggestItem",
            many=True,
            fields={
                "id": serializers.IntegerField(),
                "label": serializers.CharField(),
                "rut": serializers.CharField(allow_null=True, required=False),
            },
        )
    },
)

__all__ = [
    "schema_activate_period_ok",
    "schema_rollover_ok",
    "schema_course_roster_ok",
    "schema_export_csv",
    "schema_course_subject_bulk_upsert",
    "schema_assign_teacher_ok",
    "schema_bulk_assign_teacher_ok",
    "schema_ta_end_ok",
    "schema_calendar_between",
    "schema_students_suggest",
]
