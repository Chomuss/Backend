from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers

from .api.serializers import (
    AttendanceJustificationSerializer,
    AttendanceRecordSerializer,
    AttendanceSessionReadSerializer,
    BulkUpsertAttendanceSerializer,
    CloseSessionActionSerializer,
    CreateJustificationSerializer,
    DecideJustificationSerializer,
    OpenSessionActionSerializer,
)


# ======================================================
# Sesiones
# ======================================================
def schema_open_session():
    return extend_schema(
        operation_id="attendance_open_session",
        summary="Abrir sesión de asistencia",
        description="Crea una nueva sesión de asistencia para un Curso–Asignatura.",
        request=OpenSessionActionSerializer,
        responses={
            201: OpenApiResponse(AttendanceSessionReadSerializer, description="Sesión creada"),
            400: OpenApiResponse(description="Error de validación"),
        },
        examples=[
            OpenApiExample(
                "Apertura por bloque",
                value={
                    "period_id": 5,
                    "course_subject_id": 120,
                    "date": "2025-04-10",
                    "block_code": "B3",
                    "planned_students": 32,
                    "notes": "Salida pedagógica",
                },
            )
        ],
        tags=["Asistencia - Sesiones"],
    )


def schema_close_session():
    return extend_schema(
        operation_id="attendance_close_session",
        summary="Cerrar sesión de asistencia",
        description="Cierra una sesión abierta; no se permiten más modificaciones.",
        request=CloseSessionActionSerializer,
        responses={
            200: OpenApiResponse(AttendanceSessionReadSerializer, description="Sesión cerrada"),
            400: OpenApiResponse(description="Error de validación"),
            403: OpenApiResponse(description="Sin permiso"),
        },
        tags=["Asistencia - Sesiones"],
    )


# ======================================================
# Registros
# ======================================================
def schema_bulk_upsert_records():
    BulkResult = inline_serializer(
        name="BulkAttendanceUpsertResult",
        fields={
            "ok_ids": serializers.ListField(child=serializers.IntegerField(), default=list),
            "errors": serializers.ListField(
                child=inline_serializer(
                    name="BulkAttendanceUpsertError",
                    fields={
                        "index": serializers.IntegerField(),
                        "errors": serializers.DictField(child=serializers.ListField()),
                    },
                ),
                default=list,
            ),
        },
    )
    return extend_schema(
        operation_id="attendance_bulk_upsert",
        summary="Upsert masivo de registros",
        description="Crea o actualiza registros de asistencia para una **misma sesión**.",
        request=BulkUpsertAttendanceSerializer,
        responses={
            200: OpenApiResponse(BulkResult, description="Operación exitosa"),
            207: OpenApiResponse(BulkResult, description="Parcialmente exitoso"),
            400: OpenApiResponse(description="Error de validación"),
            403: OpenApiResponse(description="Sin permiso"),
        },
        examples=[
            OpenApiExample(
                "Carga mínima",
                value={
                    "session_id": 987,
                    "entries": [
                        {"student": 101, "status": "P"},
                        {"student": 102, "status": "A", "minutes_late": 0, "notes": "—"},
                    ],
                },
            )
        ],
        tags=["Asistencia - Registros"],
    )


def schema_apply_justification():
    ApplyReq = inline_serializer(
        name="ApplyJustificationRequest",
        fields={"justification_id": serializers.IntegerField()},
    )
    return extend_schema(
        operation_id="attendance_apply_justification",
        summary="Aplicar justificación aprobada a un registro",
        request=ApplyReq,
        responses={
            200: OpenApiResponse(AttendanceRecordSerializer),
            400: OpenApiResponse(description="Error de validación"),
            403: OpenApiResponse(description="Sin permiso"),
            404: OpenApiResponse(description="No encontrado"),
        },
        tags=["Asistencia - Registros"],
    )


# ======================================================
# Justificaciones
# ======================================================
def schema_create_justification():
    return extend_schema(
        operation_id="attendance_create_justification",
        summary="Crear justificación",
        request=CreateJustificationSerializer,
        responses={
            201: OpenApiResponse(AttendanceJustificationSerializer),
            400: OpenApiResponse(description="Error de validación"),
        },
        tags=["Asistencia - Justificaciones"],
    )


def schema_decide_justification(action: str):
    """
    action: 'approve' | 'reject' | 'annul'
    """
    title = {
        "approve": "Aprobar justificación",
        "reject": "Rechazar justificación",
        "annul": "Anular justificación",
    }.get(action, "Decidir justificación")

    return extend_schema(
        operation_id=f"attendance_{action}_justification",
        summary=title,
        request=DecideJustificationSerializer,
        responses={
            200: OpenApiResponse(AttendanceJustificationSerializer),
            400: OpenApiResponse(description="Error de validación"),
            403: OpenApiResponse(description="Sin permiso"),
            404: OpenApiResponse(description="No encontrado"),
        },
        tags=["Asistencia - Justificaciones"],
    )
