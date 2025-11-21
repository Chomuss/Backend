from __future__ import annotations

import logging
from datetime import timedelta
from typing import Dict

from django.utils import timezone

from ..models.domain import OutboxMessage, InboxMessage, BroadcastCampaign

logger = logging.getLogger(__name__)


def _count_by(qs, field: str) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for row in qs.values(field).order_by().distinct():
        key = row.get(field) or ""
        out[key] = qs.filter(**{field: key}).count()
    return out


def daily_outbox_alerts(hours: int = 24) -> dict:
    """
    Resumen de las últimas N horas: por estado, canal y ratio de éxito.
    Útil para un cron diario.
    """
    since = timezone.now() - timedelta(hours=hours)
    window = OutboxMessage.objects.filter(created_at__gte=since)

    total = window.count()
    sent = window.filter(status="SENT").count()
    failed = window.filter(status="FAILED").count()
    processing = window.filter(status="PROCESSING").count()
    pending = window.filter(status__in=["PENDING", "SCHEDULED"]).count()

    by_channel = _count_by(window, "channel")
    by_status = _count_by(window, "status")

    payload = {
        "window_hours": hours,
        "total": total,
        "sent": sent,
        "failed": failed,
        "processing": processing,
        "queued": pending,
        "by_channel": by_channel,
        "by_status": by_status,
        "success_rate": (sent / total * 100.0) if total else 0.0,
    }
    logger.info("[mensajeria][daily_outbox] %s", payload)
    return payload


def weekly_campaign_alerts(days: int = 7) -> dict:
    """
    Resumen de campañas recientes.
    """
    since = timezone.now() - timedelta(days=days)
    qs = BroadcastCampaign.objects.filter(created_at__gte=since)

    data = {
        "window_days": days,
        "total": qs.count(),
        "by_status": _count_by(qs, "status"),
        "by_channel": _count_by(qs, "channel") if hasattr(BroadcastCampaign, "channel") else {},
    }
    logger.info("[mensajeria][weekly_campaigns] %s", data)
    return data


def inbound_digest(hours: int = 24) -> dict:
    """
    Resumen de inbox para soporte/atención en ventana de tiempo.
    """
    since = timezone.now() - timedelta(hours=hours)
    qs = InboxMessage.objects.filter(received_at__gte=since)
    data = {
        "window_hours": hours,
        "total": qs.count(),
        "by_channel": _count_by(qs, "channel"),
    }
    logger.info("[mensajeria][inbound_digest] %s", data)
    return data
