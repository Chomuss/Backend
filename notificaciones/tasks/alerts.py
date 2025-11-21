from __future__ import annotations

import logging
from collections import Counter
from datetime import timedelta

from django.utils import timezone

from ..models.domain import Notification, DeliveryAttempt

logger = logging.getLogger(__name__)


def summarize_failures(*, hours: int = 24) -> dict:
    """
    Retorna un resumen de fallas en las últimas 'hours' horas.
    """
    since = timezone.now() - timedelta(hours=hours)
    notifs = Notification.objects.filter(
        is_deleted=False,
        status="FAILED",
        updated_at__gte=since,
    )
    attempts = DeliveryAttempt.objects.filter(tried_at__gte=since, status__in=["ERROR", "TIMEOUT", "BOUNCE"])

    by_channel = Counter(n.channel for n in notifs)
    by_priority = Counter(n.priority for n in notifs)
    by_provider = Counter(a.provider for a in attempts)

    data = {
        "window_hours": hours,
        "notifications_failed": notifs.count(),
        "attempts_bad": attempts.count(),
        "by_channel": dict(by_channel),
        "by_priority": dict(by_priority),
        "by_provider": dict(by_provider),
    }
    return data


def log_daily_alert(*, hours: int = 24) -> dict:
    """
    Construye y deja el alerta en logs (útil si aún no integras un mailer).
    """
    data = summarize_failures(hours=hours)
    logger.warning(
        "[NOTIF][ALERT] Fallas últimas %sh → notifs=%s attempts=%s | by_channel=%s | by_provider=%s",
        hours, data["notifications_failed"], data["attempts_bad"], data["by_channel"], data["by_provider"],
    )
    return data
