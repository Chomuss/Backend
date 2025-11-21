from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from django.db import transaction
from django.utils import timezone

from ..models.domain import (
    FeatureFlag,
    SystemSetting,
    BannerMessage,
    MaintenanceWindow,
    CoreLock,
    ApiToken,
)
from .validators import (
    validate_feature_flag_payload,
    validate_setting_payload,
    validate_banner_payload,
    validate_maintenance_payload,
    validate_token_inputs,
    hash_token,
)

@dataclass
class CommandResult:
    ok: bool
    detail: str = ""
    data: Any = None

def _ok(data: Any = None) -> CommandResult:
    return CommandResult(ok=True, data=data)

def _fail(msg: str) -> CommandResult:
    return CommandResult(ok=False, detail=msg)

# ======================================================
# Feature Flags
# ======================================================
@transaction.atomic
def upsert_feature_flag(
    *,
    slug: str,
    name: str,
    description: str = "",
    environment: str = "prod",
    is_enabled: bool = False,
    rollout_percentage: int = 100,
    conditions: Mapping[str, Any] | None = None,
    starts_at=None,
    ends_at=None,
) -> CommandResult:
    v = validate_feature_flag_payload(
        slug=slug, environment=environment, rollout_percentage=rollout_percentage,
        starts_at=starts_at, ends_at=ends_at
    )
    if not v.ok:
        return _fail(v.detail)
    obj, created = FeatureFlag.objects.get_or_create(
        slug=slug, environment=environment,
        defaults=dict(
            name=name, description=description, is_enabled=is_enabled,
            rollout_percentage=rollout_percentage, conditions=conditions or {},
            starts_at=starts_at, ends_at=ends_at
        ),
    )
    if not created:
        obj.name = name
        obj.description = description
        obj.is_enabled = is_enabled
        obj.rollout_percentage = int(rollout_percentage)
        obj.conditions = conditions or {}
        obj.starts_at = starts_at
        obj.ends_at = ends_at
        obj.save()
    return _ok(obj)

@transaction.atomic
def set_feature_flag_state(*, slug: str, environment: str = "prod", is_enabled: bool, rollout_percentage: int | None = None) -> CommandResult:
    try:
        obj = FeatureFlag.objects.get(slug=slug, environment=environment, is_deleted=False)
    except FeatureFlag.DoesNotExist:
        return _fail("FeatureFlag no encontrado.")
    obj.is_enabled = is_enabled
    if rollout_percentage is not None:
        if not (0 <= int(rollout_percentage) <= 100):
            return _fail("rollout_percentage inválido.")
        obj.rollout_percentage = int(rollout_percentage)
    obj.save(update_fields=["is_enabled", "rollout_percentage", "updated_at"])
    return _ok(obj)

@transaction.atomic
def soft_delete_feature_flag(*, slug: str, environment: str = "prod") -> CommandResult:
    try:
        obj = FeatureFlag.objects.get(slug=slug, environment=environment, is_deleted=False)
    except FeatureFlag.DoesNotExist:
        return _fail("FeatureFlag no encontrado.")
    obj.delete()
    return _ok(True)

# ======================================================
# SystemSetting
# ======================================================
@transaction.atomic
def set_setting(*, key: str, type: str, value: Any, description: str = "", is_secret: bool = False) -> CommandResult:
    v = validate_setting_payload(key=key, type=type, value=value)
    if not v.ok:
        return _fail(v.detail)
    obj, _ = SystemSetting.objects.get_or_create(key=key, defaults=dict(type=type))
    obj.type = type
    obj.value = value
    obj.description = description or obj.description
    obj.is_secret = bool(is_secret)
    obj.save()
    return _ok(obj)

@transaction.atomic
def delete_setting(*, key: str) -> CommandResult:
    try:
        obj = SystemSetting.objects.get(key=key, is_deleted=False)
    except SystemSetting.DoesNotExist:
        return _fail("Setting no encontrado.")
    obj.delete()
    return _ok(True)

# ======================================================
# BannerMessage
# ======================================================
@transaction.atomic
def create_banner(
    *,
    title: str,
    message: str,
    level: str = "INFO",
    starts_at=None,
    ends_at=None,
    is_dismissible: bool = True,
    audience: Mapping[str, Any] | None = None,
) -> CommandResult:
    v = validate_banner_payload(title=title, level=level, starts_at=starts_at, ends_at=ends_at)
    if not v.ok:
        return _fail(v.detail)
    obj = BannerMessage.objects.create(
        title=title, message=message, level=level,
        starts_at=starts_at, ends_at=ends_at, is_dismissible=is_dismissible,
        audience=audience or {},
    )
    return _ok(obj)

@transaction.atomic
def update_banner(
    banner_id: int,
    *,
    title: str | None = None,
    message: str | None = None,
    level: str | None = None,
    starts_at=None,
    ends_at=None,
    is_dismissible: bool | None = None,
    audience: Mapping[str, Any] | None = None,
) -> CommandResult:
    try:
        obj = BannerMessage.objects.get(id=banner_id, is_deleted=False)
    except BannerMessage.DoesNotExist:
        return _fail("Banner no encontrado.")
    if level is not None or starts_at is not None or ends_at is not None:
        v = validate_banner_payload(title=title or obj.title, level=level or obj.level, starts_at=starts_at or obj.starts_at, ends_at=ends_at or obj.ends_at)
        if not v.ok:
            return _fail(v.detail)
    if title is not None: obj.title = title
    if message is not None: obj.message = message
    if level is not None: obj.level = level
    if starts_at is not None: obj.starts_at = starts_at
    if ends_at is not None: obj.ends_at = ends_at
    if is_dismissible is not None: obj.is_dismissible = is_dismissible
    if audience is not None: obj.audience = audience
    obj.save()
    return _ok(obj)

@transaction.atomic
def delete_banner(banner_id: int) -> CommandResult:
    try:
        obj = BannerMessage.objects.get(id=banner_id, is_deleted=False)
    except BannerMessage.DoesNotExist:
        return _fail("Banner no encontrado.")
    obj.delete()
    return _ok(True)

# ======================================================
# MaintenanceWindow
# ======================================================
@transaction.atomic
def create_maintenance(*, scope: str, starts_at, ends_at, reason: str = "") -> CommandResult:
    v = validate_maintenance_payload(scope=scope, starts_at=starts_at, ends_at=ends_at)
    if not v.ok:
        return _fail(v.detail)
    obj = MaintenanceWindow.objects.create(scope=scope, starts_at=starts_at, ends_at=ends_at, reason=reason)
    return _ok(obj)

@transaction.atomic
def cancel_maintenance(window_id: int) -> CommandResult:
    from django.utils import timezone
    try:
        obj = MaintenanceWindow.objects.get(id=window_id, is_deleted=False)
    except MaintenanceWindow.DoesNotExist:
        return _fail("Ventana no encontrada.")
    if obj.ends_at > timezone.now():
        obj.ends_at = timezone.now()
    obj.delete()
    return _ok(True)

# ======================================================
# CoreLock
# ======================================================
@transaction.atomic
def acquire_lock(*, name: str, owner: str, ttl_seconds: int = 300) -> CommandResult:
    res = CoreLock.try_acquire(name=name, owner=owner, ttl_seconds=ttl_seconds)
    return _ok({"ok": res.ok, "detail": res.detail})

@transaction.atomic
def refresh_lock(*, name: str, ttl_seconds: int | None = None) -> CommandResult:
    try:
        lock = CoreLock.objects.get(name=name)
    except CoreLock.DoesNotExist:
        return _fail("Lock no encontrado.")
    lock.refresh(ttl_seconds=ttl_seconds)
    return _ok(True)

@transaction.atomic
def release_lock(*, name: str, owner: str | None = None) -> CommandResult:
    ok = CoreLock.release(name=name, owner=owner)
    return _ok(ok)

# ======================================================
# ApiToken
# ======================================================
@transaction.atomic
def create_api_token(
    *,
    name: str,
    scope: str = "INTERNAL",
    raw_token: str,
    created_by=None,
    expires_at=None,
) -> CommandResult:
    v = validate_token_inputs(name=name, scope=scope, raw_token=raw_token)
    if not v.ok:
        return _fail(v.detail)
    key_hash, last4 = hash_token(raw_token)
    if ApiToken.objects.filter(key_hash=key_hash, is_deleted=False).exists():
        return _fail("Token ya existe.")
    obj = ApiToken.objects.create(
        name=name, scope=scope, key_hash=key_hash, last4=last4,
        is_active=True, expires_at=expires_at, created_by=created_by
    )
    return _ok(obj)

@transaction.atomic
def revoke_api_token(*, token_id: int | None = None, key_hash: str | None = None) -> CommandResult:
    try:
        if token_id is not None:
            tok = ApiToken.objects.get(id=token_id, is_deleted=False)
        elif key_hash is not None:
            tok = ApiToken.objects.get(key_hash=key_hash, is_deleted=False)
        else:
            return _fail("Debe indicar token_id o key_hash.")
    except ApiToken.DoesNotExist:
        return _fail("Token no encontrado.")
    tok.is_active = False
    tok.save(update_fields=["is_active", "updated_at"])
    tok.delete()
    return _ok(True)

@transaction.atomic
def touch_api_token_usage(*, key_hash: str, used_by: str = "") -> CommandResult:
    try:
        tok = ApiToken.objects.get(key_hash=key_hash, is_deleted=False)
    except ApiToken.DoesNotExist:
        return _fail("Token no encontrado.")
    tok.last_used_at = timezone.now()
    tok.last_used_by = used_by or tok.last_used_by
    tok.save(update_fields=["last_used_at", "last_used_by", "updated_at"])
    return _ok(True)
