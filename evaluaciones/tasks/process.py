from __future__ import annotations

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from ..models.domain import Evaluation, PeriodClosure


@shared_task(name="evaluaciones.recompute_eval_avg")
def recompute_eval_avg(evaluation_ids: list[int] | None = None) -> dict:
    """
    Recalcula avg_cache de una o varias evaluaciones.
    Si no se pasan IDs, recalcula todas las con cambios recientes (últimos 3 días).
    """
    if evaluation_ids:
        qs = Evaluation.objects.filter(id__in=evaluation_ids)
    else:
        since = timezone.now() - timezone.timedelta(days=3)
        qs = Evaluation.objects.filter(updated_at__gte=since)

    total, ok, errors = 0, 0, []
    for ev in qs.iterator():
        total += 1
        try:
            with transaction.atomic():
                ev.recompute_average_cache()
                ok += 1
        except Exception as e:
            errors.append({"id": ev.id, "error": str(e)})
    return {"total": total, "ok": ok, "errors": errors}


@shared_task(name="evaluaciones.enforce_period_closures")
def enforce_period_closures() -> dict:
    """
    Garantiza coherencia entre PeriodClosure.is_closed y Evaluation.is_locked.
    Útil si hubo ediciones directas en DB o admin.
    """
    closed = PeriodClosure.objects.filter(is_closed=True).values_list(
        "course_subject_id", "period_id"
    )
    opened = PeriodClosure.objects.filter(is_closed=False).values_list(
        "course_subject_id", "period_id"
    )

    locked_updates = Evaluation.objects.filter(
        course_subject_id__in=[cs for cs, _ in closed],
        period_id__in=[p for _, p in closed],
        is_locked=False,
    ).update(is_locked=True)
    unlocked_updates = Evaluation.objects.filter(
        course_subject_id__in=[cs for cs, _ in opened],
        period_id__in=[p for _, p in opened],
        is_locked=True,
    ).update(is_locked=False)

    return {"locked_updates": locked_updates, "unlocked_updates": unlocked_updates}


@shared_task(name="evaluaciones.normalize_weights_snapshot")
def normalize_weights_snapshot(closure_id: int) -> dict:
    """
    Recalcula snapshot de ponderaciones para un PeriodClosure (no cierra).
    """
    try:
        c = PeriodClosure.objects.get(pk=closure_id)
    except PeriodClosure.DoesNotExist:
        return {"ok": False, "detail": "Closure no encontrado."}
    s = c.compute_weights_sum()
    c.weights_sum_snapshot = s
    c.weights_exact_100 = (s == 100)
    c.save(update_fields=["weights_sum_snapshot", "weights_exact_100", "updated_at"])
    return {"ok": True, "sum": float(s), "exact_100": c.weights_exact_100}
