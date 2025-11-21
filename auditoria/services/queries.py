from __future__ import annotations

from datetime import date, datetime
from typing import Iterable

from django.db.models import Count, Q
from django.utils import timezone

from ..models.domain import AuditEvent


# ======================================================
# Utilidades de consultas analíticas
# ======================================================
def funnel_outcomes(*, start: datetime | date, end: datetime | date, app: str | None = None) -> dict[str, int]:
    qs = AuditEvent.objects.filter(occurred_at__gte=start, occurred_at__lte=end)
    if app:
        qs = qs.filter(app=app)
    agg = qs.values("outcome").annotate(n=Count("id"))
    out = {"SUCCESS": 0, "DENIED": 0, "ERROR": 0}
    for row in agg:
        out[row["outcome"]] = row["n"]
    return out


def unique_fingerprints_count(*, start: datetime | date, end: datetime | date, app: str | None = None) -> int:
    qs = AuditEvent.objects.filter(occurred_at__gte=start, occurred_at__lte=end)
    if app:
        qs = qs.filter(app=app)
    return qs.values("fingerprint").distinct().count()


def count_events_by(*, start: datetime | date, end: datetime | date, field: str, app: str | None = None):
    """
    field: 'verb' | 'outcome' | 'severity' | 'actor_username' | 'app'
    """
    qs = AuditEvent.objects.filter(occurred_at__gte=start, occurred_at__lte=end)
    if app:
        qs = qs.filter(app=app)
    return qs.values(field).annotate(n=Count("id")).order_by("-n")


def search_events(*, q: str, limit: int = 100):
    v = (q or "").strip()
    if not v:
        return AuditEvent.objects.none()
    return (
        AuditEvent.objects.filter(
            Q(object_repr__icontains=v)
            | Q(actor_username__icontains=v)
            | Q(user_agent__icontains=v)
            | Q(request_id__iexact=v)
            | Q(batch_id__iexact=v)
        )
        .order_by("-occurred_at", "-id")[:limit]
    )
