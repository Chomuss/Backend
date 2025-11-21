from __future__ import annotations

import csv
import io
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from django.utils import timezone

from ..models.domain import AuditEvent

logger = logging.getLogger(__name__)


def _safe_str(v):
    try:
        return "" if v is None else str(v)
    except Exception:
        return ""


def export_events_csv(
    *,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
    app: Optional[str] = None,
    outcome: Optional[str] = None,
    out_dir: str = "/tmp",
    filename_prefix: str = "audit_export",
) -> str:
    """
    Exporta eventos a CSV (sin campos sensibles adicionales; incluye lo esencial).
    Devuelve la ruta al archivo generado.
    """
    qs = AuditEvent.objects.all().select_related("actor", "target_ct", "related_ct")

    if since:
        qs = qs.filter(occurred_at__gte=since)
    if until:
        qs = qs.filter(occurred_at__lte=until)
    if app:
        qs = qs.filter(app=app)
    if outcome:
        qs = qs.filter(outcome=outcome)

    headers = [
        "id", "occurred_at", "app", "verb", "outcome", "severity",
        "actor_id", "actor_username", "actor_email",
        "target_ct", "target_id", "related_ct", "related_id",
        "ip_address", "user_agent", "request_id", "batch_id",
        "object_repr", "tags", "fingerprint",
    ]

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(headers)

    for ev in qs.iterator(chunk_size=1000):
        writer.writerow([
            ev.id,
            ev.occurred_at.isoformat() if ev.occurred_at else "",
            _safe_str(ev.app),
            _safe_str(ev.verb),
            _safe_str(ev.outcome),
            _safe_str(ev.severity),
            ev.actor_id or "",
            _safe_str(getattr(ev, "actor_username", "")),
            _safe_str(getattr(ev, "actor_email", "")),
            f"{ev.target_ct.app_label}.{ev.target_ct.model}" if ev.target_ct_id else "",
            ev.target_id or "",
            f"{ev.related_ct.app_label}.{ev.related_ct.model}" if ev.related_ct_id else "",
            ev.related_id or "",
            _safe_str(ev.ip_address),
            _safe_str(ev.user_agent),
            _safe_str(ev.request_id),
            _safe_str(ev.batch_id),
            _safe_str(ev.object_repr),
            ";".join(ev.tags or []),
            _safe_str(ev.fingerprint),
        ])

    Path(out_dir).mkdir(parents=True, exist_ok=True)
    ts = timezone.now().strftime("%Y%m%d_%H%M%S")
    path = Path(out_dir) / f"{filename_prefix}_{ts}.csv"
    path.write_text(out.getvalue(), encoding="utf-8")
    logger.info("AUDIT export: %s", path)
    return str(path)
