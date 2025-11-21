from __future__ import annotations

from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets, mixins
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models.domain import (
    NotificationTemplate,
    NotificationTopic,
    Subscription,
    ChannelConfig,     
    Notification,
    NotificationAttempt,  
)
from .filters import (
    NotificationFilter,
    TemplateFilter,
    TopicFilter,
    SubscriptionFilter,
    EndpointFilter,
    AttemptFilter,
)
from .serializers import (
    NotificationTemplateReadSerializer,
    NotificationTemplateWriteSerializer,
    TopicReadSerializer,
    TopicWriteSerializer,
    SubscriptionReadSerializer,
    SubscriptionWriteSerializer,
    ChannelConfigReadSerializer,
    ChannelConfigWriteSerializer,
    NotificationReadSerializer,
    NotificationCreateSerializer,
    NotificationUpdateSerializer,
    AttemptReadSerializer,
)
from ..services import commands as cmd


# =========================
# Notification Templates
# =========================
class NotificationTemplateViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = NotificationTemplate.objects.filter(is_deleted=False)
    filterset_class = TemplateFilter
    search_fields = ("code", "name", "locale")
    ordering_fields = ("code", "locale", "version", "created_at")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return NotificationTemplateWriteSerializer
        return NotificationTemplateReadSerializer


# =========================
# Topics
# =========================
class TopicViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = NotificationTopic.objects.all()
    filterset_class = TopicFilter
    search_fields = ("slug", "name")
    ordering_fields = ("slug", "is_active", "created_at")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return TopicWriteSerializer
        return TopicReadSerializer


# =========================
# Subscriptions
# =========================
class SubscriptionViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = (
        Subscription.objects.select_related("topic", "user")
        .filter(is_deleted=False)
        .order_by("-changed_at", "-id")
    )
    filterset_class = SubscriptionFilter
    search_fields = ("recipient", "user__username")
    ordering_fields = ("changed_at", "allowed", "channel")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return SubscriptionWriteSerializer
        return SubscriptionReadSerializer

    def perform_destroy(self, instance: Subscription):
        instance.delete()


# =========================
# Channel Endpoints / Config
# =========================
class ChannelConfigViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = ChannelConfig.objects.all().order_by("type", "name")
    filterset_class = EndpointFilter
    search_fields = ("type", "name")
    ordering_fields = ("type", "name", "is_default", "is_active")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ChannelConfigWriteSerializer
        return ChannelConfigReadSerializer


# =========================
# Notifications (Outbox)
# =========================
class NotificationViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    filterset_class = NotificationFilter
    search_fields = ("recipient", "subject", "body", "recipient_display")
    ordering_fields = ("created_at", "scheduled_at", "sent_at", "priority", "status")

    def get_queryset(self):
        return (
            Notification.objects.select_related("topic", "template", "endpoint")
            .prefetch_related("attachments", "attempts")
            .filter(is_deleted=False)
            .order_by("-created_at", "-id")
        )

    def get_serializer_class(self):
        if self.action == "create":
            return NotificationCreateSerializer
        if self.action in {"update", "partial_update"}:
            return NotificationUpdateSerializer
        return NotificationReadSerializer

    # ---- acciones útiles ----
    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        obj = self.get_object()
        res = cmd.cancel_notification(notification_id=obj.id, reason=request.data.get("reason", ""))
        if not res.ok:
            return Response({"detail": res.detail or "No se pudo cancelar."}, status=status.HTTP_400_BAD_REQUEST)
        obj.refresh_from_db()
        return Response(NotificationReadSerializer(obj).data)

    @action(detail=True, methods=["get"], url_path="attempts")
    def attempts(self, request, pk=None):
        notif = self.get_object()
        qs = NotificationAttempt.objects.filter(notification_id=notif.id).order_by("-created_at", "-id")
        page = self.paginate_queryset(qs)
        ser = AttemptReadSerializer(page or qs, many=True)
        if page is not None:
            return self.get_paginated_response(ser.data)
        return Response(ser.data)


# =========================
# Attempts (global, read-only)
# =========================
class AttemptViewSet(mixins.RetrieveModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    queryset = NotificationAttempt.objects.all().order_by("-created_at", "-id")
    filterset_class = AttemptFilter
    search_fields = ("provider", "response_code")
    ordering_fields = ("created_at", "tried_at", "status", "duration_ms")

    serializer_class = AttemptReadSerializer
