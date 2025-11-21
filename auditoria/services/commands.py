from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from hashlib import sha256
from typing import Any, Iterable, Mapping

from django.contrib.contenttypes.models import ContentType
from django.db import transaction, models
from django.utils import timezone

from ..models.domain import (AuditEvent, AuditChange, AuditDailyStat,)
from .validators import validate_event_payload, validate_changes_list, normalize_tags, sanitize_context


# ------------------------------------------------------
# Infra de resultados
# ------------------------------------------------------
@dataclass(slots=True)
class CommandResult:
    ok: bool
    data: Any | None = None
    detail: str = ""


# ------------------------------------------------------
# Helpers
# ------------------------------------------------------
def _fingerprint(*, app: str, verb: str, outcome: str, target_ct_id: int | None, target_id: int | None,
                 actor_id: int | None, request_id: str = "", batch_id: str = "", object_repr: str = "") -> str:
    base = "|".join(map(str, [
        app, verb, outcome, target_ct_id or 0, target_id or 0, actor_id or 0,
        request_id or "", batch_id or "", object_repr or "",
    ]))
    return sha256(base.encode("utf-8")).hexdigest()


def _ct_for(model_or_obj: Any | None) -> tuple[int | None, int | None]:
    if not model_or_obj:
        return None, None
    if hasattr(model_or_obj, "_meta"):
        ct = ContentType.objects.get_for_model(model_or_obj, for_concrete_model=False)
        pk = getattr(model_or_obj, "pk", None)
        return ct.id, pk
    return None, None


# ------------------------------------------------------
# Comandos principales
# ------------------------------------------------------
@transaction.atomic
def record_event(
    *,
    app: str,
    verb: str,
    outcome: str = "SUCCESS",
    severity: str = "INFO",
    actor_id: int | None = None,
    actor_username: str = "",
    actor_email: str = "",
    target_model: Any | None = None,
    target_id: int | None = None,
    target_object: Any | None = None,
    related_model: Any | None = None,
    related_id: int | None = None,
    request_id: str = "",
    batch_id: str = "",
    ip_address: str | None = None,
    user_agent: str = "",
    object_repr: str = "",
    tags: Iterable[Any] = (),
    context: Any | None = None,
    diffs: Iterable[Mapping[str, Any]] = (),
    occurred_at: datetime | None = None,
    dedupe_window_seconds: int = 0,
) -> CommandResult:
    """
    Crea un AuditEvent. Si `dedupe_window_seconds > 0`, intenta deduplicar por fingerprint
    dentro de la ventana temporal.
    """
    v = validate_event_payload(app=app, verb=verb, outcome=outcome, severity=severity, occurred_at=occurred_at)
    if not v.ok:
        return CommandResult(False, detail=v.detail)
    v = validate_changes_list(diffs)
    if not v.ok:
        return CommandResult(False, detail=v.detail)

    t_ct_id = None
    t_id = target_id
    if target_object is not None:
        ct = ContentType.objects.get_for_model(target_object, for_concrete_model=False)
        t_ct_id, t_id = ct.id, getattr(target_object, "pk", None)
        if not object_repr:
            try:
                object_repr = str(target_object)[:200]
            except Exception:
                pass
    elif target_model is not None and t_id is not None:
        ct = ContentType.objects.get_for_model(target_model, for_concrete_model=False)
        t_ct_id = ct.id

    r_ct_id = None
    r_id = related_id
    if related_model is not None and r_id is not None:
        r_ct_id = ContentType.objects.get_for_model(related_model, for_concrete_model=False).id

    occurred_at = occurred_at or timezone.now()
    tags_norm = normalize_tags(tags)
    ctx_norm = sanitize_context(context)
    fp = _fingerprint(
        app=app, verb=verb, outcome=outcome,
        target_ct_id=t_ct_id, target_id=t_id,
        actor_id=actor_id, request_id=request_id, batch_id=batch_id, object_repr=object_repr,
    )

    if dedupe_window_seconds > 0:
        since = occurred_at - timedelta(seconds=dedupe_window_seconds)
        dup = (
            AuditEvent.objects
            .filter(fingerprint=fp, occurred_at__gte=since, occurred_at__lte=occurred_at)
            .order_by("-occurred_at")
            .first()
        )
        if dup:
            return CommandResult(True, dup, "duplicated")

    ev = AuditEvent.objects.create(
        occurred_at=occurred_at,
        app=app, verb=verb, outcome=outcome, severity=severity,
        actor_id=actor_id, actor_username=actor_username or "", actor_email=actor_email or "",
        target_ct_id=t_ct_id, target_id=t_id,
        related_ct_id=r_ct_id, related_id=r_id,
        ip_address=ip_address, user_agent=user_agent,
        request_id=request_id or "", batch_id=batch_id or "",
        object_repr=object_repr[:200] if object_repr else "",
        tags=tags_norm, context=ctx_norm, diffs=list(diffs or []),
        fingerprint=fp,
    )

    if diffs:
        ch_objs = [
            AuditChange(event=ev, field=str(d.get("field", ""))[:80],
                        old_value=str(d.get("old_value", "")),
                        new_value=str(d.get("new_value", "")),
                        data_type=str(d.get("data_type", ""))[:32])
            for d in diffs
        ]
        AuditChange.objects.bulk_create(ch_objs, ignore_conflicts=True)

    return CommandResult(True, ev)


def log_read(**kwargs) -> CommandResult:
    kwargs.setdefault("verb", "READ")
    kwargs.setdefault("severity", "INFO")
    return record_event(**kwargs)

def log_create(**kwargs) -> CommandResult:
    kwargs.setdefault("verb", "CREATE")
    kwargs.setdefault("severity", "INFO")
    return record_event(**kwargs)

def log_update(**kwargs) -> CommandResult:
    kwargs.setdefault("verb", "UPDATE")
    kwargs.setdefault("severity", "INFO")
    return record_event(**kwargs)

def log_delete(**kwargs) -> CommandResult:
    kwargs.setdefault("verb", "DELETE")
    kwargs.setdefault("severity", "WARNING")
    return record_event(**kwargs)

def log_error(**kwargs) -> CommandResult:
    kwargs.setdefault("outcome", "ERROR")
    kwargs.setdefault("severity", "ERROR")
    return record_event(**kwargs)


# ------------------------------------------------------
# Cambios
# ------------------------------------------------------
@transaction.atomic
def add_changes(event_id: int, changes: Iterable[dict[str, Any]]):
    v = validate_changes_list(changes)
    if not v.ok:
        return CommandResult(False, detail=v.detail)
    objs = [
        AuditChange(
            event_id=event_id,
            field=str(c.get("field", ""))[:80],
            old_value=str(c.get("old_value", "")),
            new_value=str(c.get("new_value", "")),
            data_type=str(c.get("data_type", ""))[:32],
        )
        for c in changes or []
    ]
    if objs:
        AuditChange.objects.bulk_create(objs, ignore_conflicts=True)
    return CommandResult(True, {"count": len(objs)})


# ------------------------------------------------------
# Agregados diarios
# ------------------------------------------------------
@transaction.atomic
def rollup_daily_stats(*, day: date | None = None, start: date | None = None, end: date | None = None):
    """
    Construye/actualiza AuditDailyStat desde AuditEvent.
    Usa un día específico o un rango [start, end].
    """
    if day and (start or end):
        return CommandResult(False, detail="Usa 'day' o 'start/end', no ambos.")
    if not day and not (start and end):
        day = timezone.localdate()

    if day:
        start = day
        end = day

    assert start and end
    from django.db.models.functions import TruncDate
    qs = (
        AuditEvent.objects.filter(occurred_at__date__gte=start, occurred_at__date__lte=end)
        .annotate(d=TruncDate("occurred_at"))
        .values("d", "app", "verb", "outcome")
        .annotate(n=models.Count("id"))
    )

    upserted = 0
    for row in qs:
        _, created = AuditDailyStat.objects.update_or_create(
            date=row["d"], app=row["app"], verb=row["verb"], outcome=row["outcome"],
            defaults={"count": row["n"]},
        )
        if created:
            upserted += 1

    return CommandResult(True, {"upserted": upserted})


# ------------------------------------------------------
# Mantenimiento
# ------------------------------------------------------
@transaction.atomic
def purge_events_before(*, before: datetime, hard_delete: bool = False):
    qs = AuditEvent.objects.filter(occurred_at__lt=before)
    n = qs.count()
    if hard_delete:
        AuditChange.objects.filter(event_id__in=qs.values_list("id", flat=True)).delete()
        qs.delete()
    else:
        for ev in qs.iterator(chunk_size=1000):
            ev.delete()
    return CommandResult(True, {"purged": n})
