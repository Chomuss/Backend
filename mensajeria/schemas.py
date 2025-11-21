from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiExample,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
)
from rest_framework import status

from api.serializers import (
    ContactReadSerializer,
    MessageTemplateReadSerializer,
    OutboxMessageReadSerializer,
    InboxMessageReadSerializer,
    BroadcastCampaignReadSerializer,
    ContactWriteSerializer,
    MessageTemplateWriteSerializer,
    OutboxCreateSerializer,
    AttachmentUploadSerializer,
    InboxIngestSerializer,
    BroadcastCampaignCreateSerializer,
    CampaignEnqueueSerializer,
    MarkSentSerializer,
    MarkFailedSerializer,
)

# ---------------------------
# Parámetros comunes
# ---------------------------
PARAM_Q = OpenApiParameter("q", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Búsqueda general (contactos)")
PARAM_CHANNEL = OpenApiParameter("channel", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Canal (EMAIL|SMS|WHATSAPP|PUSH)")
PARAM_STATUS = OpenApiParameter("status", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Estado")
PARAM_CAMPAIGN = OpenApiParameter("campaign", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtra por campaign_id")
PARAM_CREATED_FROM = OpenApiParameter("created_from", OpenApiTypes.DATETIME, OpenApiParameter.QUERY, description="Creado desde (ISO)")
PARAM_CREATED_TO = OpenApiParameter("created_to", OpenApiTypes.DATETIME, OpenApiParameter.QUERY, description="Creado hasta (ISO)")
PARAM_SEARCH = OpenApiParameter("search", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Buscar en asunto/cuerpo (outbox/inbox)")


# ======================================================
# Contacts
# ======================================================
def schema_for_contact_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar contactos", parameters=[PARAM_Q], responses=ContactReadSerializer),
        retrieve=extend_schema(summary="Detalle contacto", responses=ContactReadSerializer),
        create=extend_schema(summary="Crear/obtener contacto", request=ContactWriteSerializer, responses=ContactReadSerializer),
        partial_update=extend_schema(summary="Actualizar contacto", request=ContactWriteSerializer, responses=ContactReadSerializer),
        destroy=extend_schema(summary="Eliminar contacto"),
    )


# ======================================================
# Templates
# ======================================================
def schema_for_template_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar plantillas",
            parameters=[
                OpenApiParameter("code", OpenApiTypes.STR, OpenApiParameter.QUERY),
                PARAM_CHANNEL,
                OpenApiParameter("active", OpenApiTypes.BOOL, OpenApiParameter.QUERY),
            ],
            responses=MessageTemplateReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle plantilla", responses=MessageTemplateReadSerializer),
        create=extend_schema(summary="Crear plantilla", request=MessageTemplateWriteSerializer, responses=MessageTemplateReadSerializer),
        partial_update=extend_schema(summary="Actualizar plantilla", request=MessageTemplateWriteSerializer, responses=MessageTemplateReadSerializer),
        destroy=extend_schema(summary="Eliminar plantilla"),
    )


# ======================================================
# Outbox
# ======================================================
def schema_for_outbox_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar mensajes de salida",
            parameters=[PARAM_CHANNEL, PARAM_STATUS, PARAM_CAMPAIGN, PARAM_CREATED_FROM, PARAM_CREATED_TO, PARAM_SEARCH],
            responses=OutboxMessageReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle mensaje de salida", responses=OutboxMessageReadSerializer),
        create=extend_schema(
            summary="Crear mensaje de salida",
            request=OutboxCreateSerializer,
            responses={status.HTTP_201_CREATED: OutboxMessageReadSerializer},
            examples=[
                OpenApiExample(
                    "Enviar email directo",
                    value={
                        "channel": "EMAIL",
                        "to_email": "destino@dominio.com",
                        "subject": "Aviso importante",
                        "body": "Hola {{nombre}}, recordatorio de reunión.",
                        "priority": "NORMAL",
                    },
                ),
                OpenApiExample(
                    "Enviar por plantilla a contacto",
                    value={
                        "channel": "SMS",
                        "to_contact_id": 42,
                        "template_id": 3,
                        "template_context": {"nombre": "Ana"},
                        "scheduled_at": "2025-06-02T12:00:00Z",
                    },
                ),
            ],
        ),
        destroy=extend_schema(summary="Eliminar mensaje (si no está enviado)"),
    )


def schema_for_outbox_actions():
    return {
        "upload_attachments": extend_schema(
            summary="Subir adjuntos a un mensaje (si no se ha enviado)",
            request=AttachmentUploadSerializer,
            responses={status.HTTP_201_CREATED: {"type": "object", "properties": {"ok": {"type": "boolean"}, "ids": {"type": "array", "items": {"type": "integer"}}}}},
        ),
        "mark_sent": extend_schema(
            summary="Marcar como enviado (callback interno o admin)",
            request=MarkSentSerializer,
            responses={"type": "object"},
        ),
        "mark_failed": extend_schema(
            summary="Marcar como fallido (callback interno o admin)",
            request=MarkFailedSerializer,
            responses={"type": "object"},
        ),
    }


# ======================================================
# Inbox
# ======================================================
def schema_for_inbox_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar mensajes entrantes",
            parameters=[PARAM_CHANNEL, PARAM_SEARCH, OpenApiParameter("since", OpenApiTypes.DATETIME, OpenApiParameter.QUERY)],
            responses=InboxMessageReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle mensaje entrante", responses=InboxMessageReadSerializer),
        create=extend_schema(summary="Ingestar mensaje entrante (webhook/manual)", request=InboxIngestSerializer, responses=InboxMessageReadSerializer),
        destroy=extend_schema(summary="Eliminar mensaje entrante"),
    )


# ======================================================
# Campaigns
# ======================================================
def schema_for_campaign_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar campañas",
            parameters=[PARAM_CHANNEL, PARAM_STATUS],
            responses=BroadcastCampaignReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle campaña", responses=BroadcastCampaignReadSerializer),
        create=extend_schema(summary="Crear campaña", request=BroadcastCampaignCreateSerializer, responses=BroadcastCampaignReadSerializer),
        destroy=extend_schema(summary="Eliminar campaña"),
    )


def schema_for_campaign_actions():
    return {
        "enqueue": extend_schema(
            summary="Encolar destinatarios a una campaña",
            request=CampaignEnqueueSerializer,
            responses={"type": "object"},
        ),
    }
