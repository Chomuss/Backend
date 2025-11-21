from __future__ import annotations

import logging
from datetime import date, timedelta

from django.db.models import Sum

from ..models.domain import AuditDailyStat
from ...core.models.domain import CoreLock


logger = logging.getLogger(__name__)


def _with_lock(name: str, fn, *args, **kwargs):
    try:
        acquired = CoreLock.try_acquire(name=name, owner="auditoria.alerts", ttl_seconds=300)
        if not acquired.ok:
            logger.info("AUDIT alerts: lock ocupado (%s)", acquired.detail)
            return
        try:
            return fn(*args, **kwargs)
        finally:
            CoreLock.release(name, owner="auditoria.alerts")
    except Exception as e:
        logger.warning("AUDIT alerts: lock no disponible o error: %s", e)
        return fn(*args, **kwargs)


def alert_failures_spike(threshold_ratio: float = 2.0, min_events: int = 50):
    """
    Alerta simple: si hoy (parcial) hay FAILURES > threshold_ratio * promedio de últimos 7 días,
    y hay al menos min_events eventos hoy.
    """
    def _run():
        today = date.today()
        last7 = [today - timedelta(days=i) for i in range(1, 8)]

        today_fail = AuditDailyStat.objects.filter(date=today, outcome="FAILURE").aggregate(
            c=Sum("count")
        )["c"] or 0
        hist = (
            AuditDailyStat.objects.filter(date__in=last7, outcome="FAILURE")
            .values("date")
            .annotate(c=Sum("count"))
            .values_list("c", flat=True)
        )
        if not hist:
            return

        avg = (sum(hist) / max(1, len(hist)))
        if today_fail >= min_events and avg > 0 and (today_fail / avg) >= threshold_ratio:
            logger.error(
                "[AUDIT ALERT] Spike de FAILURES: hoy=%s, avg7=%.2f, ratio=%.2f",
                today_fail, avg, today_fail / avg
            )

    return _with_lock("audit_alert_failures_spike", _run)


def alert_errors_high(min_errors: int = 200):
    """
    Alerta si hoy hay más de min_errors en outcome=ERROR (si lo usas),
    o severity=ERROR/CRITICAL si haces la estadística por 'outcome'.
    """
    def _run():
        today = date.today()
        total = AuditDailyStat.objects.filter(date=today, outcome="ERROR").aggregate(c=Sum("count"))["c"] or 0
        if total >= min_errors:
            logger.error("[AUDIT ALERT] Errores elevados hoy: %s", total)

    return _with_lock("audit_alert_errors_high", _run)
