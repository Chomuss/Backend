from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiParameter, OpenApiExample, OpenApiTypes, extend_schema, extend_schema_view
)
from rest_framework import status

from .api.serializers import (
    ObservationReadSerializer,
    FollowUpReadSerializer,
    ActionReadSerializer,
    ObservationCreateSerializer,
    ObservationUpdateSerializer,
    ObservationShareSerializer,
    ObservationReassignSerializer,
    ObservationCloseSerializer,
    ObservationReopenSerializer,
    AttachmentUploadSerializer,
    FollowUpCreateSerializer,
    FollowUpCompleteSerializer,
    ActionCreateSerializer,
    ActionFulfillSerializer,
)

PARAM_STUDENT = OpenApiParameter("student", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtra por student_id")
PARAM_PERIOD = OpenApiParameter("period", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtra por period_id")
PARAM_STATUS = OpenApiParameter("status", OpenApiTypes.STR, OpenApiParameter.QUERY, description="ABIERTA|EN_GESTION|DERIVADA|CERRADA")
PARAM_TYPE = OpenApiParameter("type", OpenApiTypes.STR, OpenApiParameter.QUERY, description="ACADEMICA|CONVIVENCIA|ASISTENCIA|SALUD|SOCIAL|OTRO")
PARAM_SEVERITY = OpenApiParameter("severity", OpenApiTypes.STR, OpenApiParameter.QUERY, description="BAJA|MEDIA|ALTA|CRITICA")


def schema_for_observation_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar observaciones",
            parameters=[PARAM_STUDENT, PARAM_PERIOD, PARAM_STATUS, PARAM_TYPE, PARAM_SEVERITY],
            responses=ObservationReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle de observación", responses=ObservationReadSerializer),
        create=extend_schema(
            summary="Crear observación",
            request=ObservationCreateSerializer,
            responses={status.HTTP_201_CREATED: ObservationReadSerializer},
            examples=[
                OpenApiExample(
                    "Ejemplo creación",
                    value={
                        "student_id": 123,
                        "course_id": 45,
                        "type": "ACADEMICA",
                        "severity": "MEDIA",
                        "title": "Bajo rendimiento en Matemáticas",
                        "summary": "Dificultad sostenida en resolución de problemas.",
                        "occurred_at": "2025-05-10T10:00:00Z",
                        "sensitive": False,
                        "visibility_scope": "EQUIPO_CURSO",
                        "consent_status": "NO_APLICA",
                        "details": {"evaluaciones_bajas": 3},
                        "tag_slugs": ["rendimiento", "matematicas"],
                    },
                )
            ],
        ),
        partial_update=extend_schema(
            summary="Actualizar observación (PATCH)",
            request=ObservationUpdateSerializer,
            responses=ObservationReadSerializer,
        ),
        destroy=extend_schema(summary="Eliminar observación", responses={204: None}),
    )


def schema_for_observation_actions():
    return {
        "close": extend_schema(
            summary="Cerrar observación",
            request=ObservationCloseSerializer,
            responses={status.HTTP_200_OK: {"type": "object", "properties": {"ok": {"type": "boolean"}}}},
        ),
        "reopen": extend_schema(
            summary="Reabrir observación",
            request=ObservationReopenSerializer,
            responses={status.HTTP_200_OK: {"type": "object", "properties": {"ok": {"type": "boolean"}}}},
        ),
        "share_with_guardians": extend_schema(
            summary="Compartir con apoderados",
            request=ObservationShareSerializer,
            responses={status.HTTP_200_OK: {"type": "object", "properties": {"ok": {"type": "boolean"}}}},
        ),
        "reassign": extend_schema(
            summary="Reasignar responsable",
            request=ObservationReassignSerializer,
            responses={status.HTTP_200_OK: {"type": "object", "properties": {"ok": {"type": "boolean"}}}},
        ),
        "upload_attachments": extend_schema(
            summary="Subir adjuntos",
            request=AttachmentUploadSerializer,
            responses={status.HTTP_201_CREATED: {"type": "object", "properties": {"ok": {"type": "boolean"}}}},
        ),
    }


def schema_for_followup_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar seguimientos", responses=FollowUpReadSerializer),
        retrieve=extend_schema(summary="Detalle seguimiento", responses=FollowUpReadSerializer),
        create=extend_schema(summary="Crear seguimiento", request=FollowUpCreateSerializer, responses=FollowUpReadSerializer),
        destroy=extend_schema(summary="Eliminar seguimiento"),
    )


def schema_for_followup_actions():
    return {
        "set_status": extend_schema(
            summary="Completar seguimiento",
            request=FollowUpCompleteSerializer,
            responses={"type": "object"},
        ),
    }


def schema_for_action_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar acciones", responses=ActionReadSerializer),
        retrieve=extend_schema(summary="Detalle acción", responses=ActionReadSerializer),
        create=extend_schema(summary="Crear acción", request=ActionCreateSerializer, responses=ActionReadSerializer),
        destroy=extend_schema(summary="Eliminar acción"),
    )


def schema_for_action_actions():
    return {
        "set_compliance": extend_schema(
            summary="Marcar cumplimiento de acción",
            request=ActionFulfillSerializer,
            responses={"type": "object"},
        ),
    }
