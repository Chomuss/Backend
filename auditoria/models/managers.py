from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Iterable

from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone


# =============================================================================
# AuditEvent QuerySet / Manager
# =============================================================================
class AuditEventQS(models.QuerySet):
    def between(self, start: datetime | date, end: datetime | date) -> "AuditEventQS":
        return self.filter(occurred_at__gte=start, occurred_at__lte=end)

    def since(self, dt: datetime | date) -> "AuditEventQS":
        return self.filter(occurred_at__gte=dt)

    def last_days(self, days: int = 7) -> "AuditEventQS":
        return self.since(timezone.now() - timedelta(days=days))

    def for_app(self, app: str) -> "AuditEventQS":
        return self.filter(app=app)

    def with_verbs(self, verbs: Iterable[str]) -> "AuditEventQS":
        return self.filter(verb__in=list(verbs))

    def outcome_success(self) -> "AuditEventQS":
        return self.filter(outcome="SUCCESS")

    def outcome_denied(self) -> "AuditEventQS":
        return self.filter(outcome="DENIED")

    def outcome_error(self) -> "AuditEventQS":
        return self.filter(outcome="ERROR")

    def by_actor_id(self, user_id: int | None) -> "AuditEventQS":
        if not user_id:
            return self.none()
        return self.filter(actor_id=user_id)

    def by_username(self, username: str) -> "AuditEventQS":
        return self.filter(actor_username__iexact=username)

    def on_instance(self, obj: Any) -> "AuditEventQS":
        try:
            ct = ContentType.objects.get_for_model(obj, for_concrete_model=False)
            return self.filter(target_ct=ct, target_id=getattr(obj, "pk", None))
        except Exception:
            return self.none()

    def for_target(self, model: type[Any], obj_id: int) -> "AuditEventQS":
        ct = ContentType.objects.get_for_model(model, for_concrete_model=False)
        return self.filter(target_ct=ct, target_id=obj_id)

    def with_tag(self, tag: str) -> "AuditEventQS":
        return self.filter(tags__contains=[tag])

    def search(self, q: str) -> "AuditEventQS":
        v = (q or "").strip()
        if not v:
            return self
        return self.filter(
            models.Q(object_repr__icontains=v)
            | models.Q(actor_username__icontains=v)
            | models.Q(user_agent__icontains=v)
            | models.Q(request_id__iexact=v)
            | models.Q(batch_id__iexact=v)
        )

    def recent(self) -> "AuditEventQS":
        return self.order_by("-occurred_at", "-id")


class AuditEventManager(models.Manager):
    def get_queryset(self) -> AuditEventQS:
        return AuditEventQS(self.model, using=self._db)

    # Proxies convenientes
    def between(self, start, end): return self.get_queryset().between(start, end)
    def since(self, dt): return self.get_queryset().since(dt)
    def last_days(self, days=7): return self.get_queryset().last_days(days)
    def for_app(self, app): return self.get_queryset().for_app(app)
    def with_verbs(self, verbs): return self.get_queryset().with_verbs(verbs)
    def outcome_success(self): return self.get_queryset().outcome_success()
    def outcome_denied(self): return self.get_queryset().outcome_denied()
    def outcome_error(self): return self.get_queryset().outcome_error()
    def by_actor_id(self, user_id): return self.get_queryset().by_actor_id(user_id)
    def by_username(self, username): return self.get_queryset().by_username(username)
    def on_instance(self, obj): return self.get_queryset().on_instance(obj)
    def for_target(self, model, obj_id): return self.get_queryset().for_target(model, obj_id)
    def with_tag(self, tag): return self.get_queryset().with_tag(tag)
    def search(self, q): return self.get_queryset().search(q)
    def recent(self): return self.get_queryset().recent()


# =============================================================================
# AuditChange Manager
# =============================================================================
class AuditChangeManager(models.Manager):
    def for_event(self, event_id: int):
        return self.filter(event_id=event_id).order_by("id")

    def for_field(self, event_id: int, field: str):
        return self.filter(event_id=event_id, field=field).order_by("id")


# =============================================================================
# AuditDailyStat Manager
# =============================================================================
class AuditDailyStatManager(models.Manager):
    def for_date(self, d: date):
        return self.filter(date=d)

    def between(self, start: date, end: date):
        return self.filter(date__gte=start, date__lte=end)

    def for_app(self, app: str):
        return self.filter(app=app)

    def series(self, start: date, end: date, *, app: str | None = None, verb: str | None = None, outcome: str | None = None):
        qs = self.between(start, end)
        if app:
            qs = qs.filter(app=app)
        if verb:
            qs = qs.filter(verb=verb)
        if outcome:
            qs = qs.filter(outcome=outcome)
        return qs.order_by("date", "app", "verb", "outcome")
