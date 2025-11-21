from __future__ import annotations

import csv
import logging
from io import StringIO
from typing import Any

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.response import Response
from rest_framework.decorators import action


# =========================
# Modelos
# =========================
from ..models.domain import (
    Contact,
    MessageTemplate,
    BroadcastCampaign,
    OutboxMessage,
)

# =========================
# Serializers
# =========================
from ..api.serializers import (
    # Contacto
    ContactReadSerializer,
    ContactWriteSerializer,
    # Plantillas
    MessageTemplateReadSerializer,
    MessageTemplateWriteSerializer,
    # Campañas
    BroadcastCampaignReadSerializer,
    BroadcastCampaignWriteSerializer,
    # Outbox / Logs
    OutboxMessageReadSerializer,
)

# =========================
# Filtros
# =========================
from ..api.filters import (
    ContactFilter,
    MessageTemplateFilter,
    BroadcastCampaignFilter,
    OutboxMessageFilter,
)

# =========================
# Permisos & Throttles
# =========================
from ..api.permissions import (
    ContactAccessPermission,
    TemplateWritePermission,
    OutboxAccessPermission,
    CampaignAccessPermission,
)

from ..api.throttles import (
    BurstThrottle,
)

logger = logging.getLogger(__name__)


# ======================================================
# Base
# ======================================================
class SmartModelViewSet(viewsets.ModelViewSet):
    """
    ViewSet base con:
      - Búsqueda y ordenamiento DRF
      - Filtro django-filter (si hay filterset_class)
      - Serializer por acción (serializer_action_classes)
    """
    serializer_action_classes: dict[str, Any] = {}
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())


# ======================================================
# Contactos
# ======================================================
class ContactViewSet(SmartModelViewSet):
    queryset = Contact.objects.all()
    permission_classes = [ContactAccessPermission]
    serializer_class = ContactReadSerializer
    serializer_action_classes = {
        "create": ContactWriteSerializer,
        "update": ContactWriteSerializer,
        "partial_update": ContactWriteSerializer,
    }
    if ContactFilter:
        filterset_class = ContactFilter
    search_fields = ("name", "first_name", "last_name", "email", "phone", "source")
    ordering_fields = ("created_at", "name", "email", "phone", "active")
    ordering = ("-created_at",)

    @transaction.atomic
    def perform_create(self, serializer):
        """
        Si quieres enganchar aquí con commands.create_outbox_message u otra lógica
        en el futuro, este es un buen hook.
        """
        return super().perform_create(serializer)

    @transaction.atomic
    def perform_update(self, serializer):
        return super().perform_update(serializer)

    @transaction.atomic
    def perform_destroy(self, instance):
        return super().perform_destroy(instance)

    @action(detail=False, methods=["get"], url_path="export", throttle_classes=[BurstThrottle])
    def export(self, request):
        """
        Exporta contactos a CSV aplicando los filtros actuales.
        """
        qs = self.filter_queryset(self.get_queryset())
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "name", "email", "phone", "active", "tags", "source", "created_at"])
        for c in qs.iterator():
            tags = ",".join((c.tags or [])) if hasattr(c, "tags") and isinstance(c.tags, list) else ""
            w.writerow(
                [
                    c.id,
                    getattr(c, "name", "")
                    or f"{getattr(c, 'first_name', '')} {getattr(c, 'last_name', '')}".strip(),
                    getattr(c, "email", "") or "",
                    getattr(c, "phone", "") or "",
                    "1" if getattr(c, "active", True) else "0",
                    tags,
                    getattr(c, "source", "") or "",
                    timezone.localtime(getattr(c, "created_at")).isoformat()
                    if getattr(c, "created_at", None)
                    else "",
                ]
            )
        data = "\ufeff" + buf.getvalue()
        resp = HttpResponse(data, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="contacts.csv"'
        return resp


# ======================================================
# Plantillas
# ======================================================
class MessageTemplateViewSet(SmartModelViewSet):
    queryset = MessageTemplate.objects.all()
    permission_classes = [TemplateWritePermission]
    serializer_class = MessageTemplateReadSerializer
    serializer_action_classes = {
        "create": MessageTemplateWriteSerializer,
        "update": MessageTemplateWriteSerializer,
        "partial_update": MessageTemplateWriteSerializer,
    }
    if MessageTemplateFilter:
        filterset_class = MessageTemplateFilter 
    search_fields = ("code", "name", "subject", "body", "locale")
    ordering_fields = ("created_at", "code", "name", "channel", "is_active")
    ordering = ("code",)

    @action(detail=True, methods=["get"], url_path="preview")
    def preview(self, request, pk=None):
        """
        Previsualiza plantilla con variables simples por query (?name=Juan ...).
        """
        tpl = self.get_object()
        ctx = {k: v for k, v in request.query_params.items()}
        try:
            subject = (tpl.subject or "").format(**ctx)
            body = (tpl.body or "").format(**ctx)
        except Exception as e:
            return Response({"detail": f"Error formateando: {e}"}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {"subject": subject, "body": body, "channel": tpl.channel, "locale": tpl.locale}
        )


# ======================================================
# Campañas
# ======================================================
class BroadcastCampaignViewSet(SmartModelViewSet):
    queryset = BroadcastCampaign.objects.select_related("template").all()
    permission_classes = [CampaignAccessPermission]
    serializer_class = BroadcastCampaignReadSerializer
    serializer_action_classes = {
        "create": BroadcastCampaignWriteSerializer,
        "update": BroadcastCampaignWriteSerializer,
        "partial_update": BroadcastCampaignWriteSerializer,
    }
    if BroadcastCampaignFilter:
        filterset_class = BroadcastCampaignFilter 
    search_fields = ("name", "template__code", "template__name")
    ordering_fields = ("created_at", "status", "channel")
    ordering = ("-created_at",)

    @action(detail=True, methods=["get"], url_path="stats")
    def stats(self, request, pk=None):
        """
        Estadísticas simples de la campaña (conteo por estado).
        """
        c = self.get_object()
        qs = OutboxMessage.objects.filter(campaign=c)
        data = {
            "total": qs.count(),
            "pending": qs.filter(status="PENDING").count(),
            "scheduled": qs.filter(status="SCHEDULED").count(),
            "sent": qs.filter(status="SENT").count(),
            "failed": qs.filter(status="FAILED").count(),
        }
        return Response(data)


# ======================================================
# Outbox (bandeja de salida)
# ======================================================
class OutboxMessageViewSet(SmartModelViewSet):
    queryset = OutboxMessage.objects.select_related("campaign").all()
    permission_classes = [OutboxAccessPermission]
    serializer_class = OutboxMessageReadSerializer
    if OutboxMessageFilter:
        filterset_class = OutboxMessageFilter 
    search_fields = ("subject", "to_email", "to_phone", "error_detail")
    ordering_fields = ("created_at", "status", "channel")
    ordering = ("-created_at",)

    @action(detail=False, methods=["get"], url_path="export", throttle_classes=[BurstThrottle])
    def export(self, request):
        """
        Exporta CSV de outbox (seguro).
        """
        qs = self.filter_queryset(self.get_queryset())
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(
            [
                "id",
                "campaign_id",
                "channel",
                "subject",
                "to_email",
                "to_phone",
                "status",
                "scheduled_at",
                "created_at",
            ]
        )
        for m in qs.iterator():
            w.writerow(
                [
                    m.id,
                    getattr(m, "campaign_id", None),
                    m.channel,
                    (m.subject or "")[:140],
                    getattr(m, "to_email", "") or "",
                    getattr(m, "to_phone", "") or "",
                    m.status,
                    timezone.localtime(getattr(m, "scheduled_at")).isoformat()
                    if getattr(m, "scheduled_at", None)
                    else "",
                    timezone.localtime(getattr(m, "created_at")).isoformat()
                    if getattr(m, "created_at", None)
                    else "",
                ]
            )
        data = "\ufeff" + buf.getvalue()
        resp = HttpResponse(data, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="outbox.csv"'
        return resp
