from __future__ import annotations

import csv
import logging
from datetime import timedelta
from io import StringIO
from typing import Literal, Tuple

from django.utils import timezone
from django.http import HttpResponse

from ..models.domain import OutboxMessage, InboxMessage

logger = logging.getLogger(__name__)


def export_outbox_csv(*, since_hours: int = 24) -> Tuple[str, str]:
    """
    Genera CSV (texto) para Outbox en la ventana solicitada.
    Retorna (filename, csv_string).
    """
    since = timezone.now() - timedelta(hours=since_hours)
    qs = OutboxMessage.objects.filter(created_at__gte=since).order_by("-created_at")

    buf = StringIO()
    w = csv.writer(buf)
    headers = [
        "id", "created_at", "channel", "status",
        "to_email", "to_phone", "subject", "sent_at",
        "campaign_id", "provider_message_id", "error_message",
    ]
    w.writerow(headers)

    for m in qs:
        w.writerow([
            m.id,
            getattr(m, "created_at", None),
            getattr(m, "channel", ""),
            getattr(m, "status", ""),
            getattr(m, "to_email", ""),
            getattr(m, "to_phone", ""),
            getattr(m, "subject", ""),
            getattr(m, "sent_at", ""),
            getattr(m, "campaign_id", ""),
            getattr(m, "provider_message_id", ""),
            getattr(m, "error_message", ""),
        ])

    filename = f"outbox_{since_hours}h.csv"
    return filename, buf.getvalue()


def export_inbox_csv(*, since_hours: int = 24) -> Tuple[str, str]:
    since = timezone.now() - timedelta(hours=since_hours)
    qs = InboxMessage.objects.filter(received_at__gte=since).order_by("-received_at")

    buf = StringIO()
    w = csv.writer(buf)
    headers = ["id", "received_at", "channel", "from_email", "from_phone", "subject"]
    w.writerow(headers)
    for m in qs:
        w.writerow([
            m.id,
            getattr(m, "received_at", None),
            getattr(m, "channel", ""),
            getattr(m, "from_email", ""),
            getattr(m, "from_phone", ""),
            getattr(m, "subject", ""),
        ])
    filename = f"inbox_{since_hours}h.csv"
    return filename, buf.getvalue()


def export_http_response(kind: Literal["outbox", "inbox"], *, since_hours: int = 24) -> HttpResponse:
    """
    Helper para endpoints/admin actions.
    """
    if kind == "outbox":
        fname, csv_text = export_outbox_csv(since_hours=since_hours)
    else:
        fname, csv_text = export_inbox_csv(since_hours=since_hours)

    data = "\ufeff" + csv_text
    resp = HttpResponse(data, content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{fname}"'
    return resp
