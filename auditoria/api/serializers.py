from __future__ import annotations

from typing import Any, Optional, List

from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from ..models.domain import AuditEvent, AuditChange, AuditDailyStat
from ..services import commands as cmd
from ..policies import can_ingest_audit

User = get_user_model()


# ----------------------------------
# Helpers
# ----------------------------------
def _ensure_ok(res: cmd.CommandResult):
    if not res.ok:
        raise ValidationError(res.detail or "Operación no permitida.")
    return res.data


# ======================================================
# Read serializers
# ======================================================
class AuditChangeReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditChange
        fields = ["id", "event", "field", "old_value", "new_value", "data_type", "created_at"]
        read_only_fields = fields


class AuditEventReadSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(read_only=True)
    actor_email = serializers.CharField(read_only=True)
    target_ct_label = serializers.SerializerMethodField()
    related_ct_label = serializers.SerializerMethodField()
    changes = AuditChangeReadSerializer(many=True, read_only=True)

    class Meta:
        model = AuditEvent
        fields = [
            "id",
            "occurred_at",
            "app",
            "verb",
            "outcome",
            "severity",
            "actor",
            "actor_username",
            "actor_email",
            "target_ct",
            "target_ct_label",
            "target_id",
            "related_ct",
            "related_ct_label",
            "related_id",
            "ip_address",
            "user_agent",
            "request_id",
            "batch_id",
            "object_repr",
            "tags",
            "context",
            "diffs",
            "fingerprint",
            "created_at",
            "updated_at",
            "changes",
        ]
        read_only_fields = fields

    def get_target_ct_label(self, obj):
        try:
            return f"{obj.target_ct.app_label}.{obj.target_ct.model}" if obj.target_ct_id else None
        except Exception:
            return None

    def get_related_ct_label(self, obj):
        try:
            return f"{obj.related_ct.app_label}.{obj.related_ct.model}" if obj.related_ct_id else None
        except Exception:
            return None


class AuditDailyStatReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditDailyStat
        fields = ["id", "date", "app", "verb", "outcome", "count", "created_at", "updated_at"]
        read_only_fields = fields


# ======================================================
# Write / ingest (opcional y restringido)
# ======================================================
class AuditEventCreateSerializer(serializers.Serializer):
    # Campos principales
    app = serializers.CharField()
    verb = serializers.CharField()
    outcome = serializers.CharField(default="SUCCESS")
    severity = serializers.CharField(default="INFO")

    occurred_at = serializers.DateTimeField(required=False)
    # Actor
    actor_id = serializers.IntegerField(required=False, allow_null=True)
    actor_username = serializers.CharField(required=False, allow_blank=True, default="")
    actor_email = serializers.CharField(required=False, allow_blank=True, default="")
    # Target / Related (por ContentType ID)
    target_ct_id = serializers.IntegerField(required=False, allow_null=True)
    target_id = serializers.IntegerField(required=False, allow_null=True)
    related_ct_id = serializers.IntegerField(required=False, allow_null=True)
    related_id = serializers.IntegerField(required=False, allow_null=True)
    # Meta
    ip_address = serializers.CharField(required=False, allow_blank=True, default="")
    user_agent = serializers.CharField(required=False, allow_blank=True, default="")
    request_id = serializers.CharField(required=False, allow_blank=True, default="")
    batch_id = serializers.CharField(required=False, allow_blank=True, default="")
    object_repr = serializers.CharField(required=False, allow_blank=True, default="")
    tags = serializers.ListField(child=serializers.CharField(), required=False)
    context = serializers.JSONField(required=False)
    diffs = serializers.ListField(child=serializers.JSONField(), required=False)
    dedupe_window_seconds = serializers.IntegerField(required=False, min_value=0, default=0)

    def create(self, validated_data):
        request = self.context.get("request")
        if not request or not can_ingest_audit(request.user):
            raise ValidationError("No autorizado para ingestar auditoría.")

        # Resolver ContentTypes a modelos para el command
        kwargs: dict[str, Any] = dict(validated_data)
        tgt_ct_id = kwargs.pop("target_ct_id", None)
        rel_ct_id = kwargs.pop("related_ct_id", None)

        if tgt_ct_id:
            try:
                kwargs["target_model"] = ContentType.objects.get(id=tgt_ct_id).model_class()
            except ContentType.DoesNotExist:
                raise ValidationError("target_ct_id inválido.")
        if rel_ct_id:
            try:
                kwargs["related_model"] = ContentType.objects.get(id=rel_ct_id).model_class()
            except ContentType.DoesNotExist:
                raise ValidationError("related_ct_id inválido.")

        ev = _ensure_ok(cmd.record_event(**kwargs))
        return ev

class AuditEventWriteSerializer(serializers.Serializer):
    # Mínimos requeridos
    app = serializers.CharField()
    verb = serializers.CharField()

    # Tiempos / estado
    occurred_at = serializers.DateTimeField(required=False, allow_null=True)
    outcome = serializers.CharField(required=False, default="OK")
    severity = serializers.CharField(required=False, default="INFO")

    # Actor
    actor_id = serializers.IntegerField(required=False, allow_null=True)
    actor_username = serializers.CharField(required=False, allow_blank=True, default="")
    actor_email = serializers.EmailField(required=False, allow_blank=True)

    # Targets (por ContentType + id)
    target_ct_id = serializers.IntegerField(required=False, allow_null=True)
    target_id = serializers.IntegerField(required=False, allow_null=True)
    related_ct_id = serializers.IntegerField(required=False, allow_null=True)
    related_id = serializers.IntegerField(required=False, allow_null=True)

    # Contexto de request
    ip_address = serializers.CharField(required=False, allow_blank=True, default="")
    user_agent = serializers.CharField(required=False, allow_blank=True, default="")
    request_id = serializers.CharField(required=False, allow_blank=True, default="")
    batch_id = serializers.CharField(required=False, allow_blank=True, default="")

    # Presentación / metadatos
    object_repr = serializers.CharField(required=False, allow_blank=True, default="")
    tags = serializers.ListField(
        child=serializers.CharField(), required=False, allow_empty=True
    )
    context = serializers.JSONField(required=False)

    # Opcional: cambios atomizados
    changes = serializers.ListField(
        child=serializers.DictField(), required=False, allow_empty=True
    )

    # Opcional: fingerprint externo
    fingerprint = serializers.CharField(required=False, allow_blank=True, default="")

    def _ct(self, ct_id: Optional[int]) -> Optional[ContentType]:
        if not ct_id:
            return None
        try:
            return ContentType.objects.get(id=ct_id)
        except ContentType.DoesNotExist:
            raise ValidationError("ContentType (target/related) no encontrado.")

    def _validate_changes(self, items: Optional[List[dict[str, Any]]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for i, ch in enumerate(items or []):
            field = ch.get("field")
            if not field:
                raise ValidationError(f"changes[{i}].field es obligatorio.")
            value_type = ch.get("value_type", "str")
            out.append({
                "field": field,
                "value_type": value_type,
                "old_value": ch.get("old_value"),
                "new_value": ch.get("new_value"),
            })
        return out

    def create(self, validated_data):
        changes = self._validate_changes(validated_data.pop("changes", None))

        target_ct = self._ct(validated_data.pop("target_ct_id", None))
        related_ct = self._ct(validated_data.pop("related_ct_id", None))

        ev = AuditEvent.objects.create(
            app=validated_data["app"],
            verb=validated_data["verb"],
            occurred_at=validated_data.get("occurred_at"),
            outcome=validated_data.get("outcome", "OK"),
            severity=validated_data.get("severity", "INFO"),
            actor_id=validated_data.get("actor_id"),
            actor_username=validated_data.get("actor_username", ""),
            actor_email=validated_data.get("actor_email", ""),
            target_ct=target_ct,
            target_id=validated_data.get("target_id"),
            related_ct=related_ct,
            related_id=validated_data.get("related_id"),
            ip_address=validated_data.get("ip_address", ""),
            user_agent=validated_data.get("user_agent", ""),
            request_id=validated_data.get("request_id", ""),
            batch_id=validated_data.get("batch_id", ""),
            object_repr=validated_data.get("object_repr", ""),
            tags=validated_data.get("tags") or [],
            context=validated_data.get("context") or {},
            fingerprint=validated_data.get("fingerprint", ""),
        )

        if changes:
            AuditChange.objects.bulk_create([
                AuditChange(
                    event=ev,
                    field=c["field"],
                    value_type=c.get("value_type", "str"),
                    old_value=c.get("old_value"),
                    new_value=c.get("new_value"),
                )
                for c in changes
            ])

        return ev

    def update(self, instance: AuditEvent, validated_data):
        updatable = (
            "outcome", "severity", "ip_address", "user_agent",
            "object_repr", "tags", "context", "batch_id"
        )
        for k in updatable:
            if k in validated_data:
                setattr(instance, k, validated_data[k])
        instance.save(update_fields=[k for k in updatable if k in validated_data] + ["updated_at"])
        return instance