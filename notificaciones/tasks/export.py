from __future__ import annotations

import csv
from io import StringIO
from typing import Iterable, Optional, Tuple

from django.utils import timezone

from ..models.domain import Notification


def export_notifications_csv(
    *,
    date_from: Optional[timezone.datetime] = None,
    date_to: Optional[timezone.datetime] = None,
    statuses: Optional[Iterable[str]] = None,
    channel: Optional[str] = None,
) -> Tuple[str, bytes]:
    """
    Genera un CSV con notificaciones en el rango/criterios indicados.
    Devuelve (filename, content_bytes).
    """
    qs = Notification.objects.filter(is_deleted=False)

    if date_from:
        qs = qs.filter(created_at__gte=date_from)
    if date_to:
        qs = qs.filter(created_at__lte=date_to)
    if statuses:
        qs = qs.filter(status__in=list(statuses))
    if channel:
        qs = qs.filter(channel=channel)

    headers = [
        "id",
        "created_at",
        "channel",
        "priority",
        "status",
        "recipient",
        "subject",
        "scheduled_at",
        "sent_at",
        "endpoint",
        "retries",
        "last_error",
    ]

    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)

    for n in qs.select_related("endpoint").order_by("created_at", "id"):
        writer.writerow([
            n.id,
            timezone.localtime(n.created_at).isoformat() if n.created_at else "",
            n.channel,
            n.priority,
            n.status,
            n.recipient,
            (n.subject or "")[:120],
            timezone.localtime(n.scheduled_at).isoformat() if n.scheduled_at else "",
            timezone.localtime(n.sent_at).isoformat() if n.sent_at else "",
            f"{getattr(n.endpoint, 'provider', '')}:{getattr(n.endpoint, 'name', '')}" if n.endpoint_id else "",
            n.retries,
            (n.last_error or "")[:180],
        ])

    filename = "notifications_export.csv"
    return filename, buf.getvalue().encode("utf-8")
