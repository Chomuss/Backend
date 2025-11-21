from __future__ import annotations

import logging
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from ..models.domain import AuditEvent, AuditDailyStat
from ...core.models.domain import CoreLock

logger = logging.getLogger(__name__)


def _with_lock(name: str, fn, *args, **kwargs):
    try:
        acquired = CoreLock.try_acquire(name=name, owner="auditoria.process", ttl_seconds=900)
        if not acquired.ok:
            logger.info("AUDIT process: lock ocupado (%s)", acquired.detail)
            return
        try:
            return fn(*args, **kwargs)
        finally:
            CoreLock.release(name, owner="auditoria.process")
    except Exception as e:
        logger.warning("AUDIT process: lock no disponible o error: %s", e)
        return fn(*args, **kwargs)


def rebuild_daily_stats(date_from: date | None = None, date_to: date | None = None):
    """
    Recalcula AuditDailyStat desde cero para el rango indicado (inclusive).
    Si no se indica, procesa últimos 30 días.
    """
    def _run():
        end = date_to or date.today()
        start = date_from or (end - timedelta(days=30))

        logger.info("AUDIT: reconstruyendo métricas %s → %s", start, end)

        with transaction.atomic():
            qs = (
                AuditEvent.objects.filter(occurred_at__date__gte=start, occurred_at__date__lte=end)
                .values("occurred_at__date", "app", "verb", "outcome")
                .annotate(count=Count("id"))
                .order_by()
            )

            AuditDailyStat.objects.filter(date__gte=start, date__lte=end).delete()

            bulk = [
                AuditDailyStat(
                    date=row["occurred_at__date"],
                    app=row["app"],
                    verb=row["verb"],
                    outcome=row["outcome"],
                    count=row["count"],
                )
                for row in qs
            ]
            if bulk:
                AuditDailyStat.objects.bulk_create(bulk, batch_size=500)
        logger.info("AUDIT: métricas reconstruidas (%s filas)", len(bulk) if bulk else 0)

    return _with_lock("audit_rebuild_daily_stats", _run)


def backfill_actor_identity(limit: int = 2000):
    """
    Completa actor_username y actor_email para eventos que sí tienen actor FK pero
    sin los campos desnormalizados. Útil si añadiste campos luego de tener datos.
    """
    def _run():
        qs = AuditEvent.objects.filter(actor_id__isnull=False).filter(
            (models.Q(actor_username__isnull=True) | models.Q(actor_username=""))
            | (models.Q(actor_email__isnull=True) | models.Q(actor_email=""))
        ).select_related("actor")[:limit]

        updated = 0
        with transaction.atomic():
            for ev in qs:
                changed = False
                if ev.actor:
                    if not ev.actor_username:
                        ev.actor_username = getattr(ev.actor, "username", "") or ""
                        changed = True
                    if not ev.actor_email:
                        ev.actor_email = getattr(ev.actor, "email", "") or ""
                        changed = True
                    if changed:
                        ev.save(update_fields=["actor_username", "actor_email", "updated_at"])
                        updated += 1
        logger.info("AUDIT: backfill_actor_identity actualizado=%s", updated)

    from django.db import models  # import local para evitar contaminación global
    return _with_lock("audit_backfill_actor_identity", _run)


def purge_old_events(keep_days: int = 365) -> int:
    """
    Purga eventos más antiguos que keep_days.
    Retorna cantidad eliminada.
    """
    def _run():
        cutoff = timezone.now() - timedelta(days=keep_days)
        qs = AuditEvent.objects.filter(occurred_at__lt=cutoff)
        n = qs.count()
        qs.delete()
        logger.info("AUDIT: purga de eventos (>%sd) → %s eliminados", keep_days, n)
        return n

    result = _with_lock("audit_purge_old_events", _run)
    return int(result or 0)
