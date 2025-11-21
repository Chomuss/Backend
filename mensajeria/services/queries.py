from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from django.db.models import Count
from django.db.models.functions import TruncDate

from ..models.domain import OutboxMessage, DeliveryLog


def outbox_daily_counts(*, days: int = 14, channel: Optional[str] = None):
    """
    Serie diaria de mensajes creados/enviados/fallados.
    """
    since = date.today() - timedelta(days=days - 1)
    qs = OutboxMessage.objects.filter(created_at__date__gte=since)
    if channel:
        qs = qs.filter(channel=channel)

    created = (
        qs.annotate(d=TruncDate("created_at"))
        .values("d")
        .annotate(count=Count("id"))
        .order_by("d")
    )
    sent = (
        qs.filter(status="SENT").annotate(d=TruncDate("sent_at"))
        .values("d")
        .annotate(count=Count("id"))
        .order_by("d")
    )
    failed = (
        qs.filter(status="FAILED").annotate(d=TruncDate("updated_at"))
        .values("d")
        .annotate(count=Count("id"))
        .order_by("d")
    )
    return {"created": list(created), "sent": list(sent), "failed": list(failed)}


def campaign_delivery_breakdown(campaign_id: int):
    """
    Resumen por estado para una campaña.
    """
    qs = OutboxMessage.objects.filter(campaign_id=campaign_id)
    agg = (
        qs.values("status")
        .annotate(count=Count("id"))
        .order_by("status")
    )
    return list(agg)


def top_fail_reasons(*, limit: int = 10):
    """
    Principales códigos de error registrados en DeliveryLog (si tu proveedor los entrega).
    """
    qs = DeliveryLog.objects.filter(status="FAILED").exclude(error_code="")
    return list(qs.values("error_code").annotate(count=Count("id")).order_by("-count")[:limit])
