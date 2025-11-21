from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiParameter, OpenApiTypes, OpenApiExample,
    extend_schema, extend_schema_view
)
from rest_framework import status

from .api.serializers import (
    AuditEventReadSerializer,
    AuditEventCreateSerializer,
    AuditChangeReadSerializer,
    AuditDailyStatReadSerializer,
)

PARAM_Q = OpenApiParameter("q", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Búsqueda textual (object_repr, username, UA, request_id, batch_id)")
PARAM_SINCE = OpenApiParameter("since", OpenApiTypes.DATETIME, OpenApiParameter.QUERY, description="Filtra occurred_at >= since")
PARAM_UNTIL = OpenApiParameter("until", OpenApiTypes.DATETIME, OpenApiParameter.QUERY, description="Filtra occurred_at <= until")
PARAM_APP = OpenApiParameter("app", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Filtra por app (ej: 'observaciones')")
PARAM_VERB = OpenApiParameter("verb", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Filtra por verb (CREATE|UPDATE|DELETE|LOGIN...)")
PARAM_OUTCOME = OpenApiParameter("outcome", OpenApiTypes.STR, OpenApiParameter.QUERY, description="SUCCESS|FAILURE|DENIED")
PARAM_SEVERITY = OpenApiParameter("severity", OpenApiTypes.STR, OpenApiParameter.QUERY, description="INFO|WARNING|ERROR|CRITICAL")
PARAM_ACTOR = OpenApiParameter("actor", OpenApiTypes.INT, OpenApiParameter.QUERY, description="actor_id")
PARAM_USERNAME = OpenApiParameter("username", OpenApiTypes.STR, OpenApiParameter.QUERY, description="actor_username (iexact)")
PARAM_TARGET_CT = OpenApiParameter("target_ct", OpenApiTypes.INT, OpenApiParameter.QUERY, description="ContentType ID del modelo objetivo")
PARAM_TARGET_ID = OpenApiParameter("target_id", OpenApiTypes.INT, OpenApiParameter.QUERY, description="ID del registro objetivo")
PARAM_REQUEST_ID = OpenApiParameter("request_id", OpenApiTypes.STR, OpenApiParameter.QUERY, description="ID de request")
PARAM_BATCH_ID = OpenApiParameter("batch_id", OpenApiTypes.STR, OpenApiParameter.QUERY, description="ID de batch/lote")


def schema_for_audit_event_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar eventos de auditoría",
            parameters=[PARAM_Q, PARAM_SINCE, PARAM_UNTIL, PARAM_APP, PARAM_VERB, PARAM_OUTCOME, PARAM_SEVERITY,
                        PARAM_ACTOR, PARAM_USERNAME, PARAM_TARGET_CT, PARAM_TARGET_ID, PARAM_REQUEST_ID, PARAM_BATCH_ID],
            responses=AuditEventReadSerializer,
        ),
        retrieve=extend_schema(
            summary="Detalle de evento de auditoría",
            responses=AuditEventReadSerializer,
        ),
        create=extend_schema(
            summary="Ingestar (crear) evento de auditoría",
            request=AuditEventCreateSerializer,
            responses={status.HTTP_201_CREATED: AuditEventReadSerializer},
            examples=[
                OpenApiExample(
                    "Ejemplo de ingesta",
                    value={
                        "app": "observaciones",
                        "verb": "CREATE",
                        "outcome": "SUCCESS",
                        "severity": "INFO",
                        "actor_id": 42,
                        "actor_username": "prof.juana",
                        "actor_email": "juana@example.com",
                        "target_ct_id": 101,
                        "target_id": 123,
                        "ip_address": "203.0.113.10",
                        "user_agent": "Mozilla/5.0",
                        "request_id": "req-abc123",
                        "batch_id": "",
                        "object_repr": "OBS#123 ACADEMICA - Bajo rendimiento",
                        "tags": ["observaciones", "create"],
                        "context": {"source": "api"},
                        "diffs": [{"field": "status", "old": "ABIERTA", "new": "EN_GESTION", "type": "STR"}],
                        "dedupe_window_seconds": 10,
                    },
                )
            ],
        ),
        destroy=extend_schema(
            summary="Eliminar evento (administrativo)",
            responses={status.HTTP_204_NO_CONTENT: None},
        ),
    )


def schema_for_audit_event_actions():
    return {
        "export_csv": extend_schema(
            summary="Exportar CSV (seguro) de eventos filtrados",
            responses={status.HTTP_200_OK: {"type": "string", "format": "binary"}},
        ),
        "export_xlsx": extend_schema(
            summary="Exportar XLSX (seguro) de eventos filtrados",
            responses={status.HTTP_200_OK: {"type": "string", "format": "binary"}},
        ),
        "purge": extend_schema(
            summary="Purgar eventos antiguos según política",
            responses={status.HTTP_200_OK: {"type": "object", "properties": {"deleted": {"type": "integer"}}}},
        ),
    }


def schema_for_audit_change_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar cambios de un evento", responses=AuditChangeReadSerializer),
        retrieve=extend_schema(summary="Detalle de cambio", responses=AuditChangeReadSerializer),
    )


def schema_for_audit_stats_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar métricas diarias de auditoría",
            parameters=[
                OpenApiParameter("date_after", OpenApiTypes.DATE, OpenApiParameter.QUERY, description=">= fecha"),
                OpenApiParameter("date_before", OpenApiTypes.DATE, OpenApiParameter.QUERY, description="<= fecha"),
                OpenApiParameter("app", OpenApiTypes.STR, OpenApiParameter.QUERY, description="App"),
                OpenApiParameter("verb", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Verbo"),
                OpenApiParameter("outcome", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Outcome"),
            ],
            responses=AuditDailyStatReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle métrica diaria", responses=AuditDailyStatReadSerializer),
    )
