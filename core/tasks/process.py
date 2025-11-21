from __future__ import annotations

import logging
from datetime import timedelta

from django.utils import timezone

from ..models.domain import ApiToken, CoreLock, BannerMessage,SystemSetting, FeatureFlag

logger = logging.getLogger(__name__)

try:
    from celery import shared_task
except Exception: 
    def shared_task(*dargs, **dkwargs):
        def deco(func):
            return func
        return deco


@shared_task(name="core.process.deactivate_expired_tokens")
def deactivate_expired_tokens():
    now = timezone.now()
    qs = ApiToken.objects.filter(is_active=True, is_deleted=False, expires_at__isnull=False, expires_at__lt=now)
    n = qs.update(is_active=False)
    if n:
        logger.info("[CORE][PROCESS] Desactivados %d ApiTokens expirados.", n)
    return {"ok": True, "deactivated": n}


@shared_task(name="core.process.purge_stale_locks")
def purge_stale_locks(grace_seconds: int = 0):
    """
    Elimina locks que han superado su TTL (+grace_seconds).
    """
    now = timezone.now()
    purged = 0
    for lock in CoreLock.objects.all():
        ttl = lock.ttl_seconds + int(grace_seconds or 0)
        if lock.acquired_at <= now - timedelta(seconds=ttl):
            try:
                lock.delete()
                purged += 1
            except Exception as e:
                logger.warning("[CORE][PROCESS] No se pudo eliminar lock %s: %s", lock.name, e)
    if purged:
        logger.info("[CORE][PROCESS] Purged %d stale locks.", purged)
    return {"ok": True, "purged": purged}


@shared_task(name="core.process.autoclose_flag_windows")
def autoclose_flag_windows():
    """
    Si termina la ventana (ends_at < now) y el flag sigue activo, lo deshabilita.
    """
    now = timezone.now()
    qs = FeatureFlag.objects.filter(is_enabled=True, ends_at__isnull=False, ends_at__lt=now)
    n = qs.update(is_enabled=False)
    if n:
        logger.info("[CORE][PROCESS] Auto-desactivados %d feature flags por ventana caducada.", n)
    return {"ok": True, "updated": n}


@shared_task(name="core.process.cleanup_banners")
def cleanup_banners(mark_deleted_after_days: int = 30):
    """
    Marca como eliminados banners finalizados hace más de N días (soft delete).
    """
    cutoff = timezone.now() - timedelta(days=mark_deleted_after_days)
    qs = BannerMessage.objects.filter(is_deleted=False, ends_at__isnull=False, ends_at__lt=cutoff)
    n = 0
    for b in qs:
        try:
            b.delete()
            n += 1
        except Exception:
            pass
    if n:
        logger.info("[CORE][PROCESS] Soft-deleted %d banners antiguos.", n)
    return {"ok": True, "soft_deleted": n}


@shared_task(name="core.process.ensure_default_settings")
def ensure_default_settings():
    """
    Crea settings mínimos si no existen.
    - CORE_ALERT_EMAILS: lista de correos destino para alertas
    - CORE_MAINTENANCE_SCOPE_DEFAULT: alcance sugerido por defecto
    """
    created = 0
    defaults = [
        dict(key="CORE_ALERT_EMAILS", type="LIST", value=[],
             description="Correos de destinatarios para alertas de Core", is_secret=False),
        dict(key="CORE_MAINTENANCE_SCOPE_DEFAULT", type="STRING", value="READ_ONLY",
             description="Alcance por defecto para ventanas de mantenimiento", is_secret=False),
    ]
    for d in defaults:
        obj, was_created = SystemSetting.objects.get_or_create(key=d["key"], defaults=d)
        if was_created:
            created += 1
    if created:
        logger.info("[CORE][PROCESS] Creó %d SystemSettings por defecto.", created)
    return {"ok": True, "created": created}
