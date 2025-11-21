from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
)
from rest_framework import status


# ===============================
# Parámetros comunes (query)
# ===============================
PARAM_Q = OpenApiParameter("q", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Búsqueda simple.")
PARAM_CHANNEL = OpenApiParameter("channel", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Canal: EMAIL|SMS|PUSH|WEBHOOK")
PARAM_STATUS = OpenApiParameter("status", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Estado: QUEUED|PROCESSING|SENT|FAILED|CANCELLED")
PARAM_PRIORITY = OpenApiParameter("priority", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Prioridad: LOW|NORMAL|HIGH|CRITICAL")
PARAM_TOPIC = OpenApiParameter("topic", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Slug del tema (topic).")
PARAM_RECIPIENT = OpenApiParameter("recipient", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Email/telefono/token.")
PARAM_DATE_FROM = OpenApiParameter("date_from", OpenApiTypes.DATE, OpenApiParameter.QUERY, description="Filtrar desde (created_at).")
PARAM_DATE_TO = OpenApiParameter("date_to", OpenApiTypes.DATE, OpenApiParameter.QUERY, description="Filtrar hasta (created_at).")


# ===============================
# Templates
# ===============================
def schema_for_template_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar plantillas de notificación",
            parameters=[PARAM_Q, PARAM_CHANNEL],
            responses=OpenApiTypes.OBJECT,
        ),
        retrieve=extend_schema(
            summary="Detalle de plantilla",
            responses=OpenApiTypes.OBJECT,
        ),
        create=extend_schema(
            summary="Crear plantilla",
            request=OpenApiTypes.OBJECT,
            responses={status.HTTP_201_CREATED: OpenApiTypes.OBJECT},
            examples=[
                OpenApiExample(
                    "Ejemplo",
                    value={
                        "code": "aviso_asistencia",
                        "name": "Aviso inasistencia",
                        "channel": "EMAIL",
                        "locale": "es-CL",
                        "subject": "Aviso de inasistencia",
                        "body": "Hola {{name}}, se registró una inasistencia.",
                        "defaults": {"signature": "Colegio XYZ"},
                    },
                )
            ],
        ),
        partial_update=extend_schema(
            summary="Actualizar plantilla",
            request=OpenApiTypes.OBJECT,
            responses=OpenApiTypes.OBJECT,
        ),
        destroy=extend_schema(
            summary="Eliminar plantilla",
            responses={status.HTTP_204_NO_CONTENT: None},
        ),
    )


# ===============================
# Topics & Subscriptions
# ===============================
def schema_for_topic_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar temas de notificación", responses=OpenApiTypes.OBJECT),
        retrieve=extend_schema(summary="Detalle tema", responses=OpenApiTypes.OBJECT),
        create=extend_schema(summary="Crear tema", request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT),
        partial_update=extend_schema(summary="Actualizar tema", request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT),
        destroy=extend_schema(summary="Eliminar tema"),
    )


def schema_for_subscription_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar suscripciones",
            parameters=[PARAM_TOPIC, PARAM_CHANNEL, PARAM_RECIPIENT],
            responses=OpenApiTypes.OBJECT,
        ),
        retrieve=extend_schema(summary="Detalle suscripción", responses=OpenApiTypes.OBJECT),
        create=extend_schema(
            summary="Crear/activar suscripción",
            request=OpenApiTypes.OBJECT,
            responses={status.HTTP_201_CREATED: OpenApiTypes.OBJECT},
        ),
        partial_update=extend_schema(
            summary="Actualizar estado de suscripción",
            request=OpenApiTypes.OBJECT,
            responses=OpenApiTypes.OBJECT,
        ),
        destroy=extend_schema(summary="Eliminar suscripción"),
    )


# ===============================
# Endpoints (proveedores)
# ===============================
def schema_for_endpoint_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar endpoints de canal", parameters=[PARAM_CHANNEL], responses=OpenApiTypes.OBJECT),
        retrieve=extend_schema(summary="Detalle endpoint", responses=OpenApiTypes.OBJECT),
        create=extend_schema(summary="Crear endpoint", request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT),
        partial_update=extend_schema(summary="Actualizar endpoint", request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT),
        destroy=extend_schema(summary="Eliminar endpoint"),
    )


# ===============================
# Notifications (outbox)
# ===============================
def schema_for_notification_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar notificaciones",
            parameters=[PARAM_CHANNEL, PARAM_STATUS, PARAM_PRIORITY, PARAM_RECIPIENT, PARAM_DATE_FROM, PARAM_DATE_TO],
            responses=OpenApiTypes.OBJECT,
        ),
        retrieve=extend_schema(summary="Detalle notificación", responses=OpenApiTypes.OBJECT),
        create=extend_schema(
            summary="Crear notificación (en cola)",
            request=OpenApiTypes.OBJECT,
            responses={status.HTTP_201_CREATED: OpenApiTypes.OBJECT},
        ),
        partial_update=extend_schema(summary="Actualizar notificación", request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT),
        destroy=extend_schema(summary="Cancelar/eliminar notificación"),
    )


def schema_for_notification_actions():
    return {
        "send_now": extend_schema(
            summary="Despachar ahora",
            request=OpenApiTypes.OBJECT,
            responses={status.HTTP_200_OK: OpenApiTypes.OBJECT},
        ),
        "cancel": extend_schema(
            summary="Cancelar notificación",
            request=OpenApiTypes.OBJECT,
            responses={status.HTTP_200_OK: OpenApiTypes.OBJECT},
        ),
        "reschedule": extend_schema(
            summary="Reprogramar envío",
            request=OpenApiTypes.OBJECT,
            responses={status.HTTP_200_OK: OpenApiTypes.OBJECT},
        ),
        "attach": extend_schema(
            summary="Adjuntar archivo a notificación",
            request=OpenApiTypes.OBJECT,
            responses={status.HTTP_201_CREATED: OpenApiTypes.OBJECT},
        ),
    }


# ===============================
# Attempts (historial de envíos)
# ===============================
def schema_for_attempt_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar intentos de entrega",
            parameters=[PARAM_CHANNEL, PARAM_STATUS, PARAM_DATE_FROM, PARAM_DATE_TO],
            responses=OpenApiTypes.OBJECT,
        ),
        retrieve=extend_schema(summary="Detalle intento", responses=OpenApiTypes.OBJECT),
    )
