from __future__ import annotations

import logging
from datetime import timedelta

from django.utils import timezone

from ..models.domain import Document

logger = logging.getLogger(__name__)


def find_failed_documents(since_hours: int = 24):
    """
    Retorna queryset de documentos en FAILED en las últimas N horas.
    """
    cutoff = timezone.now() - timedelta(hours=since_hours)
    return Document.objects.filter(status="FAILED", updated_at__gte=cutoff).order_by("-updated_at")


def find_stale_pending(hours: int = 2):
    """
    Documentos PENDING con mucha antigüedad (posible stuck).
    """
    cutoff = timezone.now() - timedelta(hours=hours)
    return Document.objects.filter(status="PENDING", created_at__lte=cutoff).order_by("created_at")


def make_alert_summary() -> str:
    failed = find_failed_documents(24).count()
    stuck = find_stale_pending(2).count()
    return f"[DOCS] Fallidos (24h): {failed} | Pendientes >2h: {stuck}"


def log_daily_alert():
    """
    Uso básico: correr 1 vez al día (cron) y enviar a logs.
    Integra con tu sistema de notificaciones si lo deseas.
    """
    msg = make_alert_summary()
    logger.warning(msg)
    return {"ok": True, "summary": msg}
