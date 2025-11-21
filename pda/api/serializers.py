from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from ..models.domain import Device, UserPreference, Shortcut, FeedItem, FeedRead
from ..services import commands as cmd
from ..policies import (
    can_register_device,
    can_set_my_prefs,
    can_manage_shortcuts,
)

User = get_user_model()


# --------------------------
# Helpers
# --------------------------
class CommandError(ValidationError):
    pass


def _ensure_ok(res: cmd.CommandResult):
    if not res.ok:
        raise CommandError(res.detail or "Operación no permitida.")
    return res.data


# ==========================
# Devices
# ==========================
class DeviceReadSerializer(serializers.ModelSerializer):
    user_username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = Device
        fields = [
            "id",
            "user",
            "user_username",
            "platform",
            "device_uid",
            "name",
            "brand",
            "model",
            "os_version",
            "app_version",
            "app_build",
            "push_token",
            "last_seen",
            "last_ip",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DeviceRegisterSerializer(serializers.Serializer):
    platform = serializers.CharField()
    device_uid = serializers.CharField(max_length=100)
    name = serializers.CharField(required=False, allow_blank=True, default="")
    brand = serializers.CharField(required=False, allow_blank=True, default="")
    model = serializers.CharField(required=False, allow_blank=True, default="")
    os_version = serializers.CharField(required=False, allow_blank=True, default="")
    app_version = serializers.CharField(required=False, allow_blank=True, default="")
    app_build = serializers.CharField(required=False, allow_blank=True, default="")
    push_token = serializers.CharField(required=False, allow_blank=True, default="")
    last_ip = serializers.CharField(required=False, allow_blank=True, default="")

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_register_device(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para registrar dispositivos.")
        return _ensure_ok(
            cmd.register_device(
                user=getattr(request, "user", None),
                platform=validated_data["platform"],
                device_uid=validated_data["device_uid"],
                name=validated_data.get("name", ""),
                brand=validated_data.get("brand", ""),
                model=validated_data.get("model", ""),
                os_version=validated_data.get("os_version", ""),
                app_version=validated_data.get("app_version", ""),
                app_build=validated_data.get("app_build", ""),
                push_token=(validated_data.get("push_token") or None),
                last_ip=(validated_data.get("last_ip") or None),
            )
        )


class DeviceHeartbeatSerializer(serializers.Serializer):
    device_uid = serializers.CharField(max_length=100)
    app_version = serializers.CharField(required=False, allow_blank=True, default="")
    last_ip = serializers.CharField(required=False, allow_blank=True, default="")

    def save(self, **kwargs):
        return _ensure_ok(
            cmd.heartbeat(
                device_uid=self.validated_data["device_uid"],
                app_version=(self.validated_data.get("app_version") or None),
                last_ip=(self.validated_data.get("last_ip") or None),
            )
        )


# ==========================
# Preferences
# ==========================
class PreferenceReadSerializer(serializers.ModelSerializer):
    key = serializers.CharField()
    value = serializers.JSONField()

    class Meta:
        model = UserPreference
        fields = ["id", "user", "scope", "key", "value", "created_at", "updated_at"]
        read_only_fields = fields


class PreferenceWriteSerializer(serializers.Serializer):
    key = serializers.CharField(max_length=80)
    value = serializers.JSONField()
    scope = serializers.CharField(required=False, default="USER")

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_set_my_prefs(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para actualizar preferencias.")
        return _ensure_ok(
            cmd.set_preference(
                user=getattr(request, "user", None),
                key=validated_data["key"],
                value=validated_data["value"],
                scope=validated_data.get("scope", "USER"),
            )
        )


class PreferenceBulkSerializer(serializers.Serializer):
    scope = serializers.CharField(required=False, default="USER")
    prefs = serializers.DictField(child=serializers.JSONField())

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_set_my_prefs(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para actualizar preferencias.")
        return _ensure_ok(
            cmd.set_preferences_bulk(
                user=getattr(request, "user", None),
                payload=validated_data["prefs"],
                scope=validated_data.get("scope", "USER"),
            )
        )


# ==========================
# Shortcuts
# ==========================

class ShortcutReadSerializer(serializers.ModelSerializer):
    user_username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = Shortcut
        fields = [
            "id",
            "slug",
            "title",
            "url",
            "deeplink",
            "icon",
            "sort_order",
            "audience",
            "is_active",
            "is_deleted",
            "created_at",
            "updated_at",
            "deleted_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "deleted_at", "is_deleted"]



class ShortcutWriteSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(required=False, allow_null=True)
    title = serializers.CharField(max_length=140)
    icon = serializers.CharField(required=False, allow_blank=True, default="")
    url = serializers.CharField()
    position = serializers.IntegerField(required=False, default=0)
    is_active = serializers.BooleanField(required=False, default=True)

    def create(self, validated_data):
        request = self.context.get("request")
        req_user = getattr(request, "user", None)
        target_user_id = validated_data.get("user_id") or getattr(req_user, "id", None)
        if not can_manage_shortcuts(req_user, target_user_id):
            raise ValidationError("Sin permiso para crear shortcuts.")
        return Shortcut.objects.create(
            user_id=target_user_id,
            title=validated_data["title"],
            icon=validated_data.get("icon", ""),
            url=validated_data["url"],
            position=validated_data.get("position", 0),
            is_active=validated_data.get("is_active", True),
        )

    def update(self, instance: Shortcut, validated_data):
        request = self.context.get("request")
        if not can_manage_shortcuts(getattr(request, "user", None), instance.user_id):
            raise ValidationError("Sin permiso para editar este shortcut.")
        for k in ["title", "icon", "url", "position", "is_active"]:
            if k in validated_data:
                setattr(instance, k, validated_data[k])
        instance.save()
        return instance


# ==========================
# Feed (solo lectura + acciones via commands)
# ==========================
class FeedItemReadSerializer(serializers.ModelSerializer):
    is_read = serializers.SerializerMethodField()
    is_dismissed = serializers.SerializerMethodField()
    is_pinned = serializers.SerializerMethodField()

    class Meta:
        model = FeedItem
        fields = [
            "id",
            "title",
            "body",
            "level",
            "icon",
            "url",
            "payload",
            "starts_at",
            "ends_at",
            "created_at",
            "updated_at",
            "is_read",
            "is_dismissed",
            "is_pinned",
        ]
        read_only_fields = fields

    def _read_row(self, obj: FeedItem) -> FeedRead | None:
        request = self.context.get("request")
        user = getattr(request, "user", None) if request else None
        if not user or not user.is_authenticated:
            return None
        return FeedRead.objects.filter(user=user, feed_item=obj).first()

    def get_is_read(self, obj: FeedItem) -> bool:
        rr = self._read_row(obj)
        return bool(rr and rr.read_at)

    def get_is_dismissed(self, obj: FeedItem) -> bool:
        rr = self._read_row(obj)
        return bool(rr and rr.dismissed_at)

    def get_is_pinned(self, obj: FeedItem) -> bool:
        rr = self._read_row(obj)
        return bool(rr and rr.pinned)


class DeviceWriteSerializer(serializers.Serializer):
    platform = serializers.CharField(required=False)                 
    device_uid = serializers.CharField(max_length=100, required=False)  
    name = serializers.CharField(required=False, allow_blank=True, default="")
    brand = serializers.CharField(required=False, allow_blank=True, default="")
    model = serializers.CharField(required=False, allow_blank=True, default="")
    os_version = serializers.CharField(required=False, allow_blank=True, default="")
    app_version = serializers.CharField(required=False, allow_blank=True, default="")
    app_build = serializers.CharField(required=False, allow_blank=True, default="")
    push_token = serializers.CharField(required=False, allow_blank=True, default="")
    last_ip = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if self.instance is None:
            missing = []
            if not attrs.get("platform"):
                missing.append("platform")
            if not attrs.get("device_uid"):
                missing.append("device_uid")
            if missing:
                raise ValidationError(f"Faltan campos requeridos: {', '.join(missing)}")

        request = self.context.get("request")
        if not attrs.get("last_ip") and request:
            attrs["last_ip"] = request.META.get("REMOTE_ADDR", "") or ""
        return attrs

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_register_device(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para registrar dispositivos.")
        res = cmd.register_device(
            user=getattr(request, "user", None),
            platform=validated_data["platform"],
            device_uid=validated_data["device_uid"],
            name=validated_data.get("name", ""),
            brand=validated_data.get("brand", ""),
            model=validated_data.get("model", ""),
            os_version=validated_data.get("os_version", ""),
            app_version=validated_data.get("app_version", ""),
            app_build=validated_data.get("app_build", ""),
            push_token=(validated_data.get("push_token") or None),
            last_ip=(validated_data.get("last_ip") or None),
        )
        if not res.ok:
            raise CommandError(res.detail or "No se pudo registrar el dispositivo.")
        return res.data

    def update(self, instance: Device, validated_data):
        fields = []
        for attr in ["name", "brand", "model", "os_version", "app_version", "app_build", "push_token", "last_ip"]:
            if attr in validated_data:
                val = validated_data.get(attr)
                if getattr(instance, attr) != val:
                    setattr(instance, attr, val)
                    fields.append(attr)
        if fields:
            fields.append("updated_at")
            instance.save(update_fields=list(set(fields)))
        return instance
