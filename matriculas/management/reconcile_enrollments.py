from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db.models import Count, Q
from django.utils.timezone import localdate

from ..models.domain import Enrollment
from ..services import commands as cmd


@dataclass
class ReconcileReport:
    multiples_active: int
    fixed_multiples: int
    invalid_dates: int
    fixed_dates: int
    actives_with_enddate: int
    fixed_actives_with_enddate: int
    summary: dict[str, Any]


def reconcile(*, period_id: int | None = None, fix: bool = False, actor=None) -> dict[str, Any]:
    """
    Revisa y opcionalmente corrige:
      - múltiples matrículas activas por estudiante
      - rangos de fechas inválidos (end_date < start_date)
      - matrículas activas con end_date seteada
    """
    today = localdate()
    qs = Enrollment.objects.select_related("student", "course", "course__period")
    if period_id is not None:
        qs = qs.filter(course__period_id=period_id)

    # 1) múltiples activas por estudiante
    dupe_students = (
        qs.filter(is_active=True)
        .values("student_id")
        .annotate(cnt=Count("id"))
        .filter(cnt__gt=1)
        .values_list("student_id", flat=True)
    )
    multiples_active = len(list(dupe_students))
    fixed_multiples = 0

    if fix and multiples_active:
        for sid in dupe_students:
            actives = list(qs.filter(student_id=sid, is_active=True).order_by("-start_date", "-id"))
            keeper, extras = (actives[0], actives[1:])
            for e in extras:
                cmd.end_enrollment(enrollment=e.id, end_date=today, reason=None, actor=actor, notes="Reconcile: múltiples activas")
                fixed_multiples += 1

    # 2) fechas inválidas
    invalid = qs.filter(end_date__isnull=False).filter(end_date__lt=Q(start_date=True))
    invalid = qs.filter(end_date__isnull=False).extra(where=["end_date < start_date"])
    invalid_dates = invalid.count()
    fixed_dates = 0
    if fix and invalid_dates:
        for e in invalid.iterator():
            e.end_date = e.start_date
            e.is_active = False
            e.save(update_fields=["end_date", "is_active"])
            fixed_dates += 1

    # 3) activas con end_date
    actives_with_enddate_qs = qs.filter(is_active=True, end_date__isnull=False)
    actives_with_enddate = actives_with_enddate_qs.count()
    fixed_actives_with_enddate = 0
    if fix and actives_with_enddate:
        for e in actives_with_enddate_qs.iterator():
            e.is_active = False
            e.save(update_fields=["is_active"])
            fixed_actives_with_enddate += 1

    return {
        "ok": True,
        "multiples_active": multiples_active,
        "fixed_multiples": fixed_multiples,
        "invalid_dates": invalid_dates,
        "fixed_dates": fixed_dates,
        "actives_with_enddate": actives_with_enddate,
        "fixed_actives_with_enddate": fixed_actives_with_enddate,
    }
