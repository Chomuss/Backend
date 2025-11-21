from __future__ import annotations

import json
import logging
from typing import Any, Dict, List

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone

from ..models.domain import FeatureFlag, SystemSetting, BannerMessage, MaintenanceWindow, ApiToken

logger = logging.getLogger(__name__)

try:
    from celery import shared_task
except Exception: 
    def shared_task(*dargs, **dkwargs):
        def deco(func):
            return func
        return deco


def _safe_setting_value(setting: SystemSetting):
    return "***" if setting.is_secret else setting.value


def _serialize_flags(qs) -> List[Dict[str, Any]]:
    out = []
    for f in qs:
        out.append(dict(
            slug=f.slug,
            name=f.name,
            environment=f.environment,
            is_enabled=f.is_enabled,
            rollout_percentage=f.rollout_percentage,
            conditions=f.conditions,
            starts_at=f.starts_at.isoformat() if f.starts_at else None,
            ends_at=f.ends_at.isoformat() if f.ends_at else None,
            updated_at=f.updated_at.isoformat() if f.updated_at else None,
        ))
    return out


def _serialize_settings(qs) -> List[Dict[str, Any]]:
    out = []
    for s in qs:
        out.append(dict(
            key=s.key,
            type=s.type,
            value=_safe_setting_value(s),
            description=s.description,
            is_secret=s.is_secret,
            updated_at=s.updated_at.isoformat() if s.updated_at else None,
        ))
    return out


def _serialize_banners(qs) -> List[Dict[str, Any]]:
    out = []
    for b in qs:
        out.append(dict(
            id=b.id,
            title=b.title,
            level=b.level,
            starts_at=b.starts_at.isoformat() if b.starts_at else None,
            ends_at=b.ends_at.isoformat() if b.ends_at else None,
            dismissible=b.is_dismissible,
            audience=b.audience,
        ))
    return out


def _serialize_maintenance(qs) -> List[Dict[str, Any]]:
    out = []
    for m in qs:
        out.append(dict(
            id=m.id,
            scope=m.scope,
            reason=m.reason,
            starts_at=m.starts_at.isoformat(),
            ends_at=m.ends_at.isoformat(),
        ))
    return out


def _serialize_tokens(qs) -> List[Dict[str, Any]]:
    out = []
    for t in qs:
        out.append(dict(
            id=t.id,
            name=t.name,
            scope=t.scope,
            last4=t.last4,
            is_active=t.is_active,
            expires_at=t.expires_at.isoformat() if t.expires_at else None,
            last_used_at=t.last_used_at.isoformat() if t.last_used_at else None,
            last_used_by=t.last_used_by,
        ))
    return out


@shared_task(name="core.export.snapshot_json")
def export_core_snapshot(prefix: str = "exports/core"):
    """
    Exporta un snapshot JSON del estado Core (flags, settings, banners, mantenimiento, tokens no secretos).
    Guarda el archivo en el storage por defecto y retorna su ruta.
    """
    now = timezone.now()
    payload = dict(
        generated_at=now.isoformat(),
        feature_flags=_serialize_flags(FeatureFlag.objects.filter(is_deleted=False)),
        settings=_serialize_settings(SystemSetting.objects.filter(is_deleted=False)),
        banners=_serialize_banners(BannerMessage.objects.filter(is_deleted=False)),
        maintenance=_serialize_maintenance(MaintenanceWindow.objects.filter(is_deleted=False)),
        tokens=_serialize_tokens(ApiToken.objects.filter(is_deleted=False)),
    )
    data = json.dumps(payload, ensure_ascii=False, indent=2)
    path = f"{prefix}_{now:%Y%m%d_%H%M%S}.json"
    try:
        default_storage.save(path, ContentFile(data.encode("utf-8")))
        logger.info("[CORE][EXPORT] Snapshot exportado en %s", path)
    except Exception as e:
        logger.error("[CORE][EXPORT] Error guardando snapshot: %s", e)
        return {"ok": False, "error": str(e), "inline": payload}
    return {"ok": True, "path": path}
