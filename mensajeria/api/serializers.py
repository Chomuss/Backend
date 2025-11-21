from __future__ import annotations

from typing import Any, Iterable

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from ..models.domain import (
    Contact,
    MessageTemplate,
    OutboxMessage,
    MessageAttachment,
    DeliveryLog,
    InboxMessage,
    BroadcastCampaign,
)
from ..services import commands as cmd
from ..services.validators import validate_attachment, validate_attachments, validate_channel, validate_schedule_datetime


User = get_user_model()


# ======================================================
# Helpers
# ======================================================
def _ensure_ok(res: cmd.CommandResult):
    if not res.ok:
        raise ValidationError(res.detail or "Operación no permitida.")
    return res.data


def _validate_files(files: Iterable[Any]):
    for f in files or []:
        validate_attachment(f)


# ======================================================
# Read serializers
# ======================================================
class ContactReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        fields = ["id", "name", "email", "phone", "user", "created_at", "updated_at"]


class MessageTemplateReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageTemplate
        fields = [
            "id",
            "code",
            "name",
            "channel",
            "subject",
            "body",
            "locale",
            "version",
            "active",
            "meta",
            "created_at",
            "updated_at",
        ]


class MessageAttachmentReadSerializer(serializers.ModelSerializer):
    uploaded_by_username = serializers.CharField(source="uploaded_by.username", read_only=True)

    class Meta:
        model = MessageAttachment
        fields = ["id", "title", "file", "content_type", "size", "uploaded_by", "uploaded_by_username", "created_at"]


class DeliveryLogReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryLog
        fields = [
            "id",
            "message",
            "attempt_no",
            "provider",
            "status",
            "request_payload",
            "response_payload",
            "error_code",
            "error_message",
            "duration_ms",
            "created_at",
        ]


class InboxMessageReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = InboxMessage
        fields = [
            "id",
            "direction",
            "channel",
            "external_id",
            "sender",
            "recipient",
            "subject",
            "body",
            "received_at",
            "in_reply_to",
            "created_at",
        ]


class OutboxMessageReadSerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)
    to_contact_name = serializers.CharField(source="to_contact.name", read_only=True)
    attachments = MessageAttachmentReadSerializer(many=True, read_only=True)
    logs = DeliveryLogReadSerializer(many=True, read_only=True)

    class Meta:
        model = OutboxMessage
        fields = [
            "id",
            "channel",
            "status",
            "priority",
            "to_contact",
            "to_contact_name",
            "to_email",
            "to_phone",
            "subject",
            "body",
            "template",
            "template_context",
            "scheduled_at",
            "sent_at",
            "provider_message_id",
            "dedup_key",
            "campaign",
            "created_by",
            "created_by_username",
            "created_at",
            "updated_at",
            "attachments",
            "logs",
        ]


class BroadcastCampaignReadSerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = BroadcastCampaign
        fields = [
            "id",
            "name",
            "channel",
            "status",
            "template",
            "filters",
            "scheduled_at",
            "started_at",
            "finished_at",
            "total_targets",
            "created_by",
            "created_by_username",
            "created_at",
            "updated_at",
        ]


# ======================================================
# Write serializers
# ======================================================
class ContactWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        fields = ["id", "name", "email", "phone", "user"]

    def create(self, validated_data):
        c = cmd.get_or_create_contact(
            email=validated_data.get("email", ""),
            phone=validated_data.get("phone", ""),
            name=validated_data.get("name", ""),
            user_id=validated_data.get("user").id if validated_data.get("user") else None,
        )
        return c


class MessageTemplateWriteSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=64)
    name = serializers.CharField(max_length=120)
    channel = serializers.CharField(max_length=16)
    subject = serializers.CharField(required=False, allow_blank=True)
    body = serializers.CharField()
    locale = serializers.CharField(required=False, allow_blank=True)
    meta = serializers.JSONField(required=False)

    def create(self, validated_data):
        res = cmd.create_template(**validated_data)
        return _ensure_ok(res)


class OutboxCreateSerializer(serializers.Serializer):
    channel = serializers.CharField()
    subject = serializers.CharField(required=False, allow_blank=True)
    body = serializers.CharField(required=False, allow_blank=True)
    template_id = serializers.IntegerField(required=False, allow_null=True)
    template_context = serializers.JSONField(required=False)

    to_contact_id = serializers.IntegerField(required=False, allow_null=True)
    to_email = serializers.EmailField(required=False, allow_blank=True)
    to_phone = serializers.CharField(required=False, allow_blank=True)

    priority = serializers.CharField(required=False, default="NORMAL")
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)

    files = serializers.ListField(child=serializers.FileField(), required=False)

    campaign_id = serializers.IntegerField(required=False, allow_null=True)

    def validate(self, attrs):
        _validate_files(attrs.get("files"))
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        files = validated_data.pop("files", [])

        res = cmd.create_outbox_message(
            created_by_id=getattr(request.user, "id", None),
            **validated_data,
        )
        msg = _ensure_ok(res)

        for f in files or []:
            _ensure_ok(cmd.add_attachment(message_id=msg.id, file_obj=f, title=getattr(f, "name", ""), uploaded_by_id=getattr(request.user, "id", None)))

        return msg


class AttachmentUploadSerializer(serializers.Serializer):
    files = serializers.ListField(child=serializers.FileField())

    def validate(self, attrs):
        validate_attachments(attrs.get("files") or [])
        return attrs

    def save(self, **kwargs):
        msg: OutboxMessage = self.context["message"]
        request = self.context["request"]
        ids = []
        for f in self.validated_data.get("files", []):
            att = _ensure_ok(cmd.add_attachment(message_id=msg.id, file_obj=f, title=getattr(f, "name", ""), uploaded_by_id=getattr(request.user, "id", None)))
            ids.append(att.id)
        return {"ok": True, "ids": ids}


class InboxIngestSerializer(serializers.Serializer):
    channel = serializers.CharField()
    sender = serializers.CharField()
    recipient = serializers.CharField()
    subject = serializers.CharField(required=False, allow_blank=True)
    body = serializers.CharField(required=False, allow_blank=True)
    received_at = serializers.DateTimeField(required=False, allow_null=True)
    in_reply_to_provider_id = serializers.CharField(required=False, allow_blank=True)

    def create(self, validated_data):
        res = cmd.ingest_inbox(**validated_data)
        return _ensure_ok(res)


class MarkSentSerializer(serializers.Serializer):
    provider_message_id = serializers.CharField(required=False, allow_blank=True)
    log_payload = serializers.JSONField(required=False)

    def save(self, **kwargs):
        msg: OutboxMessage = self.context["message"]
        res = cmd.mark_sent(
            message_id=msg.id,
            provider_message_id=self.validated_data.get("provider_message_id") or None,
            log_payload=self.validated_data.get("log_payload"),
        )
        _ensure_ok(res)
        return {"ok": True}


class MarkFailedSerializer(serializers.Serializer):
    error = serializers.CharField()
    log_payload = serializers.JSONField(required=False)

    def save(self, **kwargs):
        msg: OutboxMessage = self.context["message"]
        res = cmd.mark_failed(
            message_id=msg.id,
            error=self.validated_data["error"],
            log_payload=self.validated_data.get("log_payload"),
        )
        _ensure_ok(res)
        return {"ok": True}


class BroadcastCampaignCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=140)
    channel = serializers.CharField()
    template_id = serializers.IntegerField(required=False, allow_null=True)
    filters = serializers.JSONField(required=False)
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)

    def create(self, validated_data):
        request = self.context["request"]
        res = cmd.create_campaign(created_by_id=getattr(request.user, "id", None), **validated_data)
        return _ensure_ok(res)


class CampaignEnqueueSerializer(serializers.Serializer):
    contact_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)
    template_context = serializers.JSONField(required=False)

    def save(self, **kwargs):
        campaign: BroadcastCampaign = self.context["campaign"]
        contacts = list(Contact.objects.filter(id__in=self.validated_data["contact_ids"]))
        res = cmd.campaign_enqueue_contacts(
            campaign_id=campaign.id,
            contacts=contacts,
            template_context=self.validated_data.get("template_context") or {},
        )
        _ensure_ok(res)
        return {"ok": True}


class BroadcastCampaignWriteSerializer(serializers.Serializer):
    """
    Serializer de escritura para campañas:
    - create(): delega en cmd.create_campaign (mantiene reglas de negocio en un solo lugar)
    - update(): permite editar nombre, canal, template, filtros y fecha programada
                (ajusta status DRAFT/SCHEDULED si la campaña aún no inicia)
    """
    name = serializers.CharField(max_length=140)
    channel = serializers.CharField()
    template_id = serializers.IntegerField(required=False, allow_null=True)
    filters = serializers.JSONField(required=False)
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate(self, attrs):
        # Canal válido
        if "channel" in attrs:
            validate_channel(attrs["channel"])

        # Fecha programada válida
        if "scheduled_at" in attrs:
            validate_schedule_datetime(scheduled_at=attrs.get("scheduled_at"))

        # Template existente y del mismo canal
        tid = attrs.get("template_id")
        if tid is not None:
            tpl = (
                MessageTemplate.objects.filter(id=tid, active=True).first()
                or MessageTemplate.objects.filter(id=tid).first()
            )
            if not tpl:
                raise ValidationError({"template_id": "El template indicado no existe."})
            channel = attrs.get("channel") or getattr(self.instance, "channel", None)
            if channel and tpl.channel != channel:
                raise ValidationError({"template_id": "El template no corresponde al canal indicado."})

        return attrs

    # ------------ create ------------
    def create(self, validated_data):
        request = self.context.get("request")
        res = cmd.create_campaign(
            name=validated_data["name"],
            channel=validated_data["channel"],
            template_id=validated_data.get("template_id"),
            filters=validated_data.get("filters") or {},
            scheduled_at=validated_data.get("scheduled_at"),
            created_by_id=(getattr(getattr(request, "user", None), "id", None) if request else None),
        )
        from .serializers import _ensure_ok 
        return _ensure_ok(res)

    # ------------ update ------------
    def update(self, instance: BroadcastCampaign, validated_data):
        # Campos editables
        if "name" in validated_data:
            instance.name = validated_data["name"]
        if "channel" in validated_data:
            instance.channel = validated_data["channel"]
        if "template_id" in validated_data:
            instance.template_id = validated_data["template_id"]
        if "filters" in validated_data:
            instance.filters = validated_data.get("filters") or {}
        if "scheduled_at" in validated_data:
            sch = validated_data["scheduled_at"]
            instance.scheduled_at = sch
            if not getattr(instance, "started_at", None) and instance.status in ("DRAFT", "SCHEDULED"):
                instance.status = "SCHEDULED" if sch else "DRAFT"

        instance.full_clean()
        instance.save()
        return instance