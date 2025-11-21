from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from django.db import transaction
from django.utils import timezone

from ..models.domain import (
    AppClient, 
    Device,
    UserPreference,
    FeedItem,
    FeedRead,
)
from .validators import (
    validate_device_payload,
    validate_pref_key,
    validate_pref_scope,
    validate_min_supported_version,
)


@dataclass
class CommandResult:
    ok: bool
    data: Any = None
    detail: str = ""


def _ok(data=None) -> CommandResult:
    return CommandResult(True, data=data)


def _fail(msg: str) -> CommandResult:
    return CommandResult(False, detail=msg)


# =====================================
# Dispositivos
# =====================================
@transaction.atomic
def register_device(
    *,
    user: Optional[Any],    
    platform: str,
    device_uid: str,
    name: str = "",
    brand: str = "",
    model: str = "",
    os_version: str = "",
    app_version: str = "",
    app_build: str = "",
    push_token: str | None = None,
    last_ip: str | None = None,
) -> CommandResult:
    v = validate_device_payload(platform=platform, device_uid=device_uid, push_token=push_token, app_version=app_version)
    if not v.ok:
        return _fail(v.detail)

    dev, created = Device.objects.select_for_update().get_or_create(
        device_uid=device_uid,
        defaults={
            "user": user,
            "platform": platform,
            "name": name,
            "brand": brand,
            "model": model,
            "os_version": os_version,
            "app_version": app_version,
            "app_build": app_build,
            "push_token": push_token or "",
            "last_ip": last_ip,
            "last_seen": timezone.now(),
            "status": "ACTIVE",
        },
    )
    if not created:
        fields: list[str] = []
        if user and dev.user_id != getattr(user, "id", None):
            dev.user = user
            fields.append("user")
        for attr, val in [
            ("platform", platform),
            ("name", name),
            ("brand", brand),
            ("model", model),
            ("os_version", os_version),
            ("app_version", app_version),
            ("app_build", app_build),
        ]:
            if val and getattr(dev, attr) != val:
                setattr(dev, attr, val)
                fields.append(attr)
        if push_token is not None and dev.push_token != push_token:
            dev.push_token = push_token
            fields.append("push_token")
        if last_ip and dev.last_ip != last_ip:
            dev.last_ip = last_ip
            fields.append("last_ip")
        dev.last_seen = timezone.now()
        fields.extend(["last_seen", "updated_at"])
        dev.save(update_fields=list(set(fields)))
    return _ok(dev)


@transaction.atomic
def heartbeat(
    *,
    device_uid: str,
    app_version: str | None = None,
    last_ip: str | None = None,
) -> CommandResult:
    dev = Device.objects.filter(device_uid=device_uid, is_deleted=False).first()
    if not dev:
        return _fail("Dispositivo no encontrado.")
    if dev.status == "BLOCKED":
        return _fail("Dispositivo bloqueado.")

    if app_version:
        dev.app_version = app_version
    if last_ip:
        dev.last_ip = last_ip
    dev.last_seen = timezone.now()
    dev.save(update_fields=["app_version", "last_ip", "last_seen", "updated_at"])
    return _ok(dev)


@transaction.atomic
def set_device_status(*, device_uid: str, status: str) -> CommandResult:
    dev = Device.objects.filter(device_uid=device_uid, is_deleted=False).first()
    if not dev:
        return _fail("Dispositivo no encontrado.")
    if status not in ("ACTIVE", "BLOCKED", "RETIRED"):
        return _fail("Estado inválido.")
    dev.status = status
    dev.save(update_fields=["status", "updated_at"])
    return _ok(dev)


# =====================================
# Actualizaciones de app
# =====================================
def check_update(
    *,
    platform: str,
    package_id: str,
    client_version: str | None,
) -> CommandResult:
    v = validate_min_supported_version(platform=platform, package_id=package_id, client_version=client_version)
    if not v.ok:
        return _fail(v.detail)
    return _ok(v.data)


# =====================================
# Preferencias
# =====================================
@transaction.atomic
def set_preference(*, user: Any, key: str, value, scope: str = "USER") -> CommandResult:
    vk = validate_pref_key(key)
    if not vk.ok:
        return _fail(vk.detail)
    vs = validate_pref_scope(scope)
    if not vs.ok:
        return _fail(vs.detail)

    pref, _ = UserPreference.objects.update_or_create(
        user=user,
        scope=scope,
        key=key,
        defaults={"value": value},
    )
    return _ok(pref)


@transaction.atomic
def set_preferences_bulk(*, user: Any, payload: dict[str, object], scope: str = "USER") -> CommandResult:
    if not isinstance(payload, dict):
        return _fail("Payload debe ser un objeto {key: value}.")
    saved = []
    for k, v in payload.items():
        res = set_preference(user=user, key=str(k), value=v, scope=scope)
        if not res.ok:
            return _fail(f"Preferencia '{k}': {res.detail}")
        saved.append(res.data)
    return _ok(saved)


# =====================================
# Feed: lecturas/acciones
# =====================================
@transaction.atomic
def mark_feed_read(*, user: Any, feed_item_id: int) -> CommandResult:
    item = FeedItem.objects.filter(id=feed_item_id, is_deleted=False).first()
    if not item:
        return _fail("Feed no encontrado.")
    fr, _ = FeedRead.objects.get_or_create(user=user, feed_item=item)
    if not fr.read_at:
        fr.read_at = timezone.now()
        fr.save(update_fields=["read_at", "updated_at"])
    return _ok(fr)


@transaction.atomic
def dismiss_feed(*, user: Any, feed_item_id: int) -> CommandResult:
    item = FeedItem.objects.filter(id=feed_item_id, is_deleted=False).first()
    if not item:
        return _fail("Feed no encontrado.")
    fr, _ = FeedRead.objects.get_or_create(user=user, feed_item=item)
    if not fr.dismissed_at:
        fr.dismissed_at = timezone.now()
        fr.save(update_fields=["dismissed_at", "updated_at"])
    return _ok(fr)


@transaction.atomic
def set_feed_pin(*, user: Any, feed_item_id: int, pinned: bool = True) -> CommandResult:
    item = FeedItem.objects.filter(id=feed_item_id, is_deleted=False).first()
    if not item:
        return _fail("Feed no encontrado.")
    fr, _ = FeedRead.objects.get_or_create(user=user, feed_item=item)
    if fr.pinned != pinned:
        fr.pinned = pinned
        fr.save(update_fields=["pinned", "updated_at"])
    return _ok(fr)

# --- helpers de versión (simple y robusto) ---
def _version_tuple(v: str | None) -> tuple[int, int, int]:
    """
    Convierte '1.2.3', '1.2', '1.2.3-beta+1' en una tupla comparable (1,2,3).
    Valores faltantes se rellenan con 0. Sufijos no numéricos se ignoran.
    """
    if not v:
        return (0, 0, 0)
    parts = []
    for p in str(v).split("."):
        num = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(num) if num else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3]) 


def _get_app_client(platform: str, package_id: str):
    """
    Obtiene el registro activo de AppClient para (platform, package_id).
    Si tienes múltiples, toma el más recientemente actualizado.
    """
    return (
        AppClient.objects.filter(platform=platform, package_id=package_id, is_active=True)
        .order_by("-updated_at", "-id")
        .first()
    )


# =====================================
# Actualizaciones de app
# =====================================
def check_update(
    *,
    platform: str,
    package_id: str,
    client_version: str | None,
) -> CommandResult:
    """
    Devuelve la política de actualización para el cliente:
    - required: el cliente está por debajo del mínimo soportado
    - recommended: hay una versión más nueva disponible
    - force: indicador de actualización forzada (campo del AppClient o requerido)
    - links/metadatos de descarga
    """
    app = _get_app_client(platform=platform, package_id=package_id)
    if not app:
        return _fail("AppClient no registrado para esta plataforma/paquete.")

    min_supported = getattr(app, "min_supported_version", getattr(app, "min_version", None))
    latest = getattr(app, "latest_version", getattr(app, "current_version", None))
    download_url = getattr(app, "download_url", getattr(app, "store_url", ""))
    force_update = bool(getattr(app, "force_update", False))
    changelog = getattr(app, "changelog", getattr(app, "release_notes", "")) or ""
    rollout_percent = getattr(app, "rollout_percent", None)

    client_t = _version_tuple(client_version)
    min_t = _version_tuple(min_supported)
    latest_t = _version_tuple(latest)

    required = bool(min_supported) and (client_t < min_t)
    recommended = bool(latest) and (client_t < latest_t)
    force = bool(force_update or required)

    data = {
        "platform": getattr(app, "platform", platform),
        "package_id": getattr(app, "package_id", package_id),
        "client_version": client_version,
        "min_supported_version": min_supported,
        "latest_version": latest,
        "required": required,
        "recommended": recommended,
        "force": force,
        "download_url": download_url,
        "changelog": changelog,
        "rollout_percent": rollout_percent,
        "app_client_id": getattr(app, "id", None),
        "app_name": getattr(app, "name", ""),
    }
    return _ok(data)
