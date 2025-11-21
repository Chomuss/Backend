from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional

from django.contrib.contenttypes.models import ContentType
from django.db.models import Count, Q
from django.db.models.functions import TruncDate, TruncHour
from django.utils import timezone

from .models.domain import AuditEvent, AuditChange, AuditDailyStat


# ======================================================
# Lecturas básicas / detalle
# ======================================================
def get_event(event_id: int) -> Optional[AuditEvent]:
    return (
        AuditEvent.objects.select_related("actor", "target_ct", "related_ct")
        .prefetch_related("changes")
        .filter(pk=event_id)
        .first()
    )


def list_events(
    *,
    app: Optional[str] = None,
    verbs: Iterable[str] = (),
    outcomes: Iterable[str] = (),
    severities: Iterable[str] = (),
    actor_id: Optional[int] = None,
    username: Optional[str] = None,
    target_model: type | None = None,
    target_id: Optional[int] = None,
    since: datetime | date | None = None,
    until: datetime | date | None = None,
    q: Optional[str] = None,
    tags: Iterable[str] = (),
):
    qs = AuditEvent.objects.all()

    if app:
        qs = qs.filter(app=app)
    if verbs:
        qs = qs.filter(verb__in=list(verbs))
    if outcomes:
        qs = qs.filter(outcome__in=list(outcomes))
    if severities:
        qs = qs.filter(severity__in=list(severities))

    if actor_id:
        qs = qs.filter(actor_id=actor_id)
    if username:
        qs = qs.filter(actor_username__iexact=username)

    if target_model and target_id:
        ct = ContentType.objects.get_for_model(target_model, for_concrete_model=False)
        qs = qs.filter(target_ct=ct, target_id=target_id)

    if since:
        qs = qs.filter(occurred_at__gte=since)
    if until:
        qs = qs.filter(occurred_at__lte=until)

    if q:
        v = q.strip()
        qs = qs.filter(
            Q(object_repr__icontains=v)
            | Q(actor_username__icontains=v)
            | Q(user_agent__icontains=v)
            | Q(request_id__iexact=v)
            | Q(batch_id__iexact=v)
        )

    if tags:
        qs = qs.filter(tags__contains=list(tags))

    return qs.order_by("-occurred_at", "-id")


def list_recent_errors(limit: int = 50):
    return AuditEvent.objects.filter(outcome="ERROR").order_by("-occurred_at", "-id")[:limit]


def actor_timeline(user_id: int, days: int = 7):
    start = timezone.now() - timedelta(days=days)
    return (
        AuditEvent.objects.filter(actor_id=user_id, occurred_at__gte=start)
        .order_by("-occurred_at", "-id")
    )


def target_history(model: type, obj_id: int):
    ct = ContentType.objects.get_for_model(model, for_concrete_model=False)
    return (
        AuditEvent.objects.filter(target_ct=ct, target_id=obj_id)
        .select_related("actor")
        .prefetch_related("changes")
        .order_by("-occurred_at", "-id")
    )


# ======================================================
# Analítica / agregados
# ======================================================
def daily_stats_series(
    *, start: date, end: date, app: str | None = None, verb: str | None = None, outcome: str | None = None
):
    qs = AuditDailyStat.objects.between(start, end)
    if app:
        qs = qs.filter(app=app)
    if verb:
        qs = qs.filter(verb=verb)
    if outcome:
        qs = qs.filter(outcome=outcome)
    return qs.order_by("date", "app", "verb", "outcome")


def aggregate_by_day(*, start: datetime | date, end: datetime | date, app: str | None = None):
    qs = AuditEvent.objects.filter(occurred_at__gte=start, occurred_at__lte=end)
    if app:
        qs = qs.filter(app=app)
    return (
        qs.annotate(d=TruncDate("occurred_at"))
        .values("d", "verb", "outcome")
        .annotate(n=Count("id"))
        .order_by("d", "verb", "outcome")
    )


def aggregate_heatmap_by_hour(*, start: datetime | date, end: datetime | date, app: str | None = None):
    qs = AuditEvent.objects.filter(occurred_at__gte=start, occurred_at__lte=end)
    if app:
        qs = qs.filter(app=app)
    return (
        qs.annotate(h=TruncHour("occurred_at"))
        .values("h", "verb")
        .annotate(n=Count("id"))
        .order_by("h", "verb")
    )


def top_verbs(*, start: datetime | date, end: datetime | date, app: str | None = None, limit: int = 10):
    qs = AuditEvent.objects.filter(occurred_at__gte=start, occurred_at__lte=end)
    if app:
        qs = qs.filter(app=app)
    return qs.values("verb").annotate(n=Count("id")).order_by("-n")[:limit]


def top_outcomes(*, start: datetime | date, end: datetime | date, app: str | None = None):
    qs = AuditEvent.objects.filter(occurred_at__gte=start, occurred_at__lte=end)
    if app:
        qs = qs.filter(app=app)
    return qs.values("outcome").annotate(n=Count("id")).order_by("outcome")


def top_actors(*, start: datetime | date, end: datetime | date, app: str | None = None, limit: int = 10):
    qs = AuditEvent.objects.filter(occurred_at__gte=start, occurred_at__lte=end)
    if app:
        qs = qs.filter(app=app)
    return (
        qs.values("actor_id", "actor_username")
        .annotate(n=Count("id"))
        .order_by("-n")[:limit]
    )


def tags_cloud(limit: int = 50):
    """
    Heurística simple: contamos ocurrencias de tags exactos usando grupo de contextos comunes.
    (Para conteo exacto por tag en JSON list se necesitaría extracción lateral; mantenemos aproximado.)
    """
    return (
        AuditEvent.objects.exclude(tags=[])
        .values("tags")
        .annotate(n=Count("id"))
        .order_by("-n")[:limit]
    )
