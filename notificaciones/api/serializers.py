from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from ..models.domain import (
    ChannelConfig,
    Notification,
    NotificationAttempt,
    NotificationTemplate,
    NotificationTopic,
    Subscription,
)
from ..services import commands as cmd
from ..policies import (
    can_manage_channels,
    can_edit_notification,
    can_trigger_send,
)

User = get_user_model()


# --------------------------
# Helpers
# --------------------------
def _ensure_ok(res: cmd.CommandResult):
    if not res.ok:
        raise ValidationError(res.detail or "Operación no permitida.")
    return res.data


# ==========================
# ChannelConfig
# ==========================
class ChannelConfigReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChannelConfig
        fields = [
            "id", "type", "name", "is_active",
            "settings", "rate_limit_per_minute",
            "created_at", "updated_at",
        ]
        read_only_fields = fields


class ChannelConfigWriteSerializer(serializers.Serializer):
    type = serializers.CharField() 
    name = serializers.CharField(max_length=120)
    is_active = serializers.BooleanField(required=False, default=True)
    settings = serializers.JSONField(required=False)
    rate_limit_per_minute = serializers.IntegerField(required=False, min_value=0)

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_manage_channels(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar canales.")
        return _ensure_ok(cmd.upsert_channel(**validated_data))

    def update(self, instance: ChannelConfig, validated_data):
        request = self.context.get("request")
        if not can_manage_channels(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para administrar canales.")
        payload = {"id": instance.id, **validated_data}
        return _ensure_ok(cmd.upsert_channel(**payload))


# ==========================
# Notification Attempts
# ==========================
class AttemptReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationAttempt
        fields = [
            "id", "notification", "channel", "status",
            "provider_msg_id", "error_detail",
            "response_payload", "created_at", "finished_at", "duration_ms",
        ]
        read_only_fields = fields


# ==========================
# Notifications
# ==========================
class NotificationReadSerializer(serializers.ModelSerializer):
    channel_name = serializers.CharField(source="channel.name", read_only=True)
    user_username = serializers.CharField(source="user.username", read_only=True)
    attempts = AttemptReadSerializer(many=True, read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id", "channel", "channel_name",
            "user", "user_username",
            "to", "subject", "body_text", "body_html",
            "priority", "status",
            "scheduled_at", "sent_at",
            "metadata", "error_message", "retries",
            "created_at", "updated_at",
            "attempts",
        ]
        read_only_fields = [
            "id", "status", "sent_at", "error_message", "retries",
            "created_at", "updated_at", "attempts",
        ]


class NotificationCreateSerializer(serializers.Serializer):
    channel_id = serializers.IntegerField()
    to = serializers.CharField()
    subject = serializers.CharField(required=False, allow_blank=True, default="")
    body_text = serializers.CharField(required=False, allow_blank=True, default="")
    body_html = serializers.CharField(required=False, allow_blank=True, default="")
    priority = serializers.CharField(required=False, default="NORMAL")
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)
    metadata = serializers.JSONField(required=False)

    def create(self, validated_data):
        request = self.context.get("request")
        created_by = getattr(request, "user", None)
        res = cmd.create_notification(created_by=created_by, **validated_data)
        return _ensure_ok(res)


class NotificationUpdateSerializer(serializers.Serializer):
    to = serializers.CharField(required=False)
    subject = serializers.CharField(required=False, allow_blank=True)
    body_text = serializers.CharField(required=False, allow_blank=True)
    body_html = serializers.CharField(required=False, allow_blank=True)
    priority = serializers.CharField(required=False)
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)
    metadata = serializers.JSONField(required=False)

    def update(self, instance: Notification, validated_data):
        request = self.context.get("request")
        if not can_edit_notification(getattr(request, "user", None), instance):
            raise ValidationError("Sin permiso para editar esta notificación.")
        res = cmd.update_notification(notification_id=instance.id, patch=validated_data)
        return _ensure_ok(res)


# ---- Acciones de dominio ----
class NotificationEnqueueSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        notif: Notification = self.context["notification"]
        request = self.context.get("request")
        if not can_edit_notification(getattr(request, "user", None), notif):
            raise ValidationError("Sin permiso para encolar esta notificación.")
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        _ensure_ok(cmd.enqueue_notification(notification_id=notif.id))
        return {"ok": True}


class NotificationCancelSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        notif: Notification = self.context["notification"]
        request = self.context.get("request")
        if not can_edit_notification(getattr(request, "user", None), notif):
            raise ValidationError("Sin permiso para cancelar esta notificación.")
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        _ensure_ok(cmd.cancel_notification(notification_id=notif.id))
        return {"ok": True}


class NotificationSendNowSerializer(serializers.Serializer):
    force = serializers.BooleanField(required=False, default=False)

    def save(self, **kwargs):
        notif: Notification = self.context["notification"]
        request = self.context.get("request")
        if not can_trigger_send(getattr(request, "user", None), notif):
            raise ValidationError("Sin permiso para disparar envío.")
        _ensure_ok(cmd.send_now(notification_id=notif.id, force=self.validated_data.get("force", False)))
        return {"ok": True}


# ==========================
# Templates
# ==========================
class NotificationTemplateReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationTemplate
        fields = [
            "id", "code", "name", "channel", "locale",
            "subject", "body", "version",
            "is_active", "defaults",
            "created_at", "updated_at",
        ]
        read_only_fields = fields


class NotificationTemplateWriteSerializer(serializers.Serializer):
    code = serializers.SlugField(max_length=64)
    name = serializers.CharField(max_length=140)
    channel = serializers.CharField(required=False, default="EMAIL")
    locale = serializers.CharField(required=False, default="es-CL")
    subject = serializers.CharField(required=False, allow_blank=True, default="")
    body = serializers.CharField()
    version = serializers.IntegerField(required=False, min_value=1, default=1)
    is_active = serializers.BooleanField(required=False, default=True)
    defaults = serializers.JSONField(required=False)

    def create(self, validated_data):
        return NotificationTemplate.objects.create(**validated_data)

    def update(self, instance: NotificationTemplate, validated_data):
        for k, v in validated_data.items():
            setattr(instance, k, v)
        instance.save(update_fields=[*validated_data.keys(), "updated_at"])
        return instance


# ==========================
# Topics
# ==========================
class TopicReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationTopic
        fields = ["id", "slug", "name", "description", "default_channel", "is_active", "created_at", "updated_at"]
        read_only_fields = fields


class TopicWriteSerializer(serializers.Serializer):
    slug = serializers.SlugField(max_length=64)
    name = serializers.CharField(max_length=140)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    default_channel = serializers.CharField(required=False, default="EMAIL")
    is_active = serializers.BooleanField(required=False, default=True)

    def create(self, validated_data):
        return NotificationTopic.objects.create(**validated_data)

    def update(self, instance: NotificationTopic, validated_data):
        for k, v in validated_data.items():
            setattr(instance, k, v)
        instance.save(update_fields=[*validated_data.keys(), "updated_at"])
        return instance


# ==========================
# Subscriptions
# ==========================
class SubscriptionReadSerializer(serializers.ModelSerializer):
    user_username = serializers.CharField(source="user.username", read_only=True)
    topic_slug = serializers.CharField(source="topic.slug", read_only=True)

    class Meta:
        model = Subscription
        fields = [
            "id", "user", "user_username", "recipient", "channel",
            "topic", "topic_slug", "allowed", "reason",
            "changed_at", "created_at", "updated_at",
        ]
        read_only_fields = ["changed_at", "created_at", "updated_at"]


class SubscriptionWriteSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(required=False, allow_null=True)
    recipient = serializers.CharField(required=False, allow_blank=True, default="")
    channel = serializers.CharField(required=False, default="EMAIL")
    topic_id = serializers.IntegerField()
    allowed = serializers.BooleanField(required=False, default=True)
    reason = serializers.CharField(required=False, allow_blank=True, default="")

    def create(self, validated_data):
        return Subscription.objects.create(
            user_id=validated_data.get("user_id"),
            recipient=validated_data.get("recipient", ""),
            channel=validated_data.get("channel", "EMAIL"),
            topic_id=validated_data["topic_id"],
            allowed=validated_data.get("allowed", True),
            reason=validated_data.get("reason", ""),
        )

    def update(self, instance: Subscription, validated_data):
        for k, v in validated_data.items():
            if k == "topic_id":
                setattr(instance, "topic_id", v)
            elif k == "user_id":
                setattr(instance, "user_id", v)
            else:
                setattr(instance, k, v)
        instance.save(update_fields=[*validated_data.keys(), "updated_at"])
        return instance
