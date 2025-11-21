from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from ..models.domain import (
    FeatureFlag, SystemSetting, BannerMessage, MaintenanceWindow, CoreLock, ApiToken,
)
from ..services import commands as cmd
from ..policies import can_view_secret_settings

User = get_user_model()

# ----------------------------------
# Helpers
# ----------------------------------
def _ensure_ok(res: cmd.CommandResult):
    if not res.ok:
        raise ValidationError(res.detail or "Operación no permitida.")
    return res.data


# ======================================================
# Feature Flags
# ======================================================
class FeatureFlagReadSerializer(serializers.ModelSerializer):
    active_now = serializers.SerializerMethodField()

    class Meta:
        model = FeatureFlag
        fields = [
            "id", "slug", "name", "description", "environment",
            "is_enabled", "rollout_percentage", "conditions",
            "starts_at", "ends_at", "active_now",
            "created_at", "updated_at",
        ]
        read_only_fields = fields

    def get_active_now(self, obj: FeatureFlag) -> bool:
        return obj.is_active_now()


class FeatureFlagWriteSerializer(serializers.Serializer):
    slug = serializers.CharField(max_length=64)
    name = serializers.CharField(max_length=140)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    environment = serializers.CharField(required=False, default="prod")
    is_enabled = serializers.BooleanField(required=False, default=False)
    rollout_percentage = serializers.IntegerField(required=False, min_value=0, max_value=100, default=100)
    conditions = serializers.JSONField(required=False)
    starts_at = serializers.DateTimeField(required=False, allow_null=True)
    ends_at = serializers.DateTimeField(required=False, allow_null=True)

    def create(self, validated_data):
        return _ensure_ok(cmd.upsert_feature_flag(**validated_data))

    def update(self, instance: FeatureFlag, validated_data):
        payload = {
            "slug": instance.slug,
            "name": validated_data.get("name", instance.name),
            "description": validated_data.get("description", instance.description),
            "environment": validated_data.get("environment", instance.environment),
            "is_enabled": validated_data.get("is_enabled", instance.is_enabled),
            "rollout_percentage": validated_data.get("rollout_percentage", instance.rollout_percentage),
            "conditions": validated_data.get("conditions", instance.conditions),
            "starts_at": validated_data.get("starts_at", instance.starts_at),
            "ends_at": validated_data.get("ends_at", instance.ends_at),
        }
        return _ensure_ok(cmd.upsert_feature_flag(**payload))


class FeatureFlagStateSerializer(serializers.Serializer):
    is_enabled = serializers.BooleanField()
    rollout_percentage = serializers.IntegerField(required=False, min_value=0, max_value=100)

    def save(self, **kwargs):
        ff: FeatureFlag = self.context["flag"]
        return _ensure_ok(
            cmd.set_feature_flag_state(
                slug=ff.slug,
                environment=ff.environment,
                is_enabled=self.validated_data["is_enabled"],
                rollout_percentage=self.validated_data.get("rollout_percentage"),
            )
        )


# ======================================================
# System Settings
# ======================================================
class SystemSettingReadSerializer(serializers.ModelSerializer):
    value = serializers.SerializerMethodField()

    class Meta:
        model = SystemSetting
        fields = ["id", "key", "type", "value", "description", "is_secret", "created_at", "updated_at"]
        read_only_fields = fields

    def get_value(self, obj: SystemSetting):
        request = self.context.get("request")
        if obj.is_secret and (not request or not can_view_secret_settings(request.user)):
            return "***"
        return obj.value


class SystemSettingWriteSerializer(serializers.Serializer):
    key = serializers.CharField(max_length=80)
    type = serializers.CharField()
    value = serializers.JSONField(required=False, allow_null=True)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    is_secret = serializers.BooleanField(required=False, default=False)

    def create(self, validated_data):
        return _ensure_ok(cmd.set_setting(**validated_data))

    def update(self, instance: SystemSetting, validated_data):
        payload = {
            "key": instance.key,
            "type": validated_data.get("type", instance.type),
            "value": validated_data.get("value", instance.value),
            "description": validated_data.get("description", instance.description),
            "is_secret": validated_data.get("is_secret", instance.is_secret),
        }
        return _ensure_ok(cmd.set_setting(**payload))


# ======================================================
# Banners
# ======================================================
class BannerReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = BannerMessage
        fields = [
            "id", "title", "message", "level", "starts_at", "ends_at",
            "is_dismissible", "audience", "created_at", "updated_at",
        ]
        read_only_fields = fields


class BannerWriteSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=140)
    message = serializers.CharField()
    level = serializers.CharField(required=False, default="INFO")
    starts_at = serializers.DateTimeField(required=False, allow_null=True)
    ends_at = serializers.DateTimeField(required=False, allow_null=True)
    is_dismissible = serializers.BooleanField(required=False, default=True)
    audience = serializers.JSONField(required=False)

    def create(self, validated_data):
        return _ensure_ok(cmd.create_banner(**validated_data))

    def update(self, instance: BannerMessage, validated_data):
        return _ensure_ok(cmd.update_banner(instance.id, **validated_data))


# ======================================================
# Maintenance
# ======================================================
class MaintenanceReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaintenanceWindow
        fields = ["id", "scope", "reason", "starts_at", "ends_at", "created_at", "updated_at", "is_deleted"]
        read_only_fields = fields


class MaintenanceCreateSerializer(serializers.Serializer):
    scope = serializers.CharField()
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()

    def create(self, validated_data):
        return _ensure_ok(cmd.create_maintenance(**validated_data))


class MaintenanceCancelSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        mw: MaintenanceWindow = self.context["window"]
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        _ensure_ok(cmd.cancel_maintenance(mw.id))
        return {"ok": True}


# ======================================================
# CoreLock (acciones)
# ======================================================
class LockReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = CoreLock
        fields = ["id", "name", "acquired_by", "acquired_at", "ttl_seconds", "created_at", "updated_at"]
        read_only_fields = fields


class LockAcquireSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    owner = serializers.CharField(max_length=120)
    ttl_seconds = serializers.IntegerField(required=False, min_value=1, default=300)

    def save(self, **kwargs):
        res = cmd.acquire_lock(**self.validated_data)
        return _ensure_ok(res)


class LockRefreshSerializer(serializers.Serializer):
    ttl_seconds = serializers.IntegerField(required=False, min_value=1)

    def save(self, **kwargs):
        name: str = self.context["name"]
        return _ensure_ok(cmd.refresh_lock(name=name, ttl_seconds=self.validated_data.get("ttl_seconds")))


class LockReleaseSerializer(serializers.Serializer):
    owner = serializers.CharField(required=False, allow_blank=True, default="")

    def save(self, **kwargs):
        name: str = self.context["name"]
        return _ensure_ok(cmd.release_lock(name=name, owner=self.validated_data.get("owner") or None))


# ======================================================
# Api Tokens
# ======================================================
class ApiTokenReadSerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = ApiToken
        fields = [
            "id", "name", "scope", "last4", "is_active", "expires_at",
            "last_used_at", "last_used_by", "created_by", "created_by_username",
            "created_at", "updated_at",
        ]
        read_only_fields = fields


class ApiTokenCreateSerializer(serializers.Serializer):
    name = serializers.CharField()
    scope = serializers.CharField(required=False, default="INTERNAL")
    raw_token = serializers.CharField(write_only=True)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)

    def create(self, validated_data):
        request = self.context.get("request")
        created_by = getattr(request, "user", None) if request else None
        res = cmd.create_api_token(
            name=validated_data["name"],
            scope=validated_data.get("scope", "INTERNAL"),
            raw_token=validated_data["raw_token"],
            created_by=created_by,
            expires_at=validated_data.get("expires_at"),
        )
        return _ensure_ok(res)


class ApiTokenRevokeSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        tok: ApiToken = self.context["token"]
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        _ensure_ok(cmd.revoke_api_token(token_id=tok.id))
        return {"ok": True}
