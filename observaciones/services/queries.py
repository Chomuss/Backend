from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Tuple

from django.db.models import Count, Q

from ..models.domain import Observation, FollowUp, Action


# ======================================================
# Dashboards / analítica rápida
# ======================================================
def observations_status_counts(*, period_id: int | None = None, course_id: int | None = None) -> Dict[str, int]:
    qs = Observation.objects.all()
    if period_id:
        qs = qs.filter(period_id=period_id)
    if course_id:
        qs = qs.filter(course_id=course_id)
    rows = qs.values("status").annotate(n=Count("id"))
    out = defaultdict(int)
    for r in rows:
        out[r["status"]] = r["n"]
    return dict(out)


def observations_severity_counts(*, period_id: int | None = None) -> Dict[str, int]:
    qs = Observation.objects.all()
    if period_id:
        qs = qs.filter(period_id=period_id)
    rows = qs.values("severity").annotate(n=Count("id"))
    out = defaultdict(int)
    for r in rows:
        out[r["severity"]] = r["n"]
    return dict(out)


def top_observation_tags(*, limit: int = 10) -> List[Tuple[str, int]]:
    rows = (
        Observation.objects.filter(tags__active=True)
        .values("tags__name")
        .annotate(n=Count("id"))
        .order_by("-n", "tags__name")[:limit]
    )
    return [(r["tags__name"], r["n"]) for r in rows]


def student_observation_summary(*, student_id: int, period_id: int | None = None) -> Dict[str, Any]:
    qs = Observation.objects.filter(student_id=student_id)
    if period_id:
        qs = qs.filter(period_id=period_id)
    return {
        "total": qs.count(),
        "abiertas": qs.filter(~Q(status="CERRADA")).count(),
        "cerradas": qs.filter(status="CERRADA").count(),
        "severidad": dict(qs.values_list("severity").annotate(n=Count("id"))),
        "tags_top": top_observation_tags_for_student(student_id=student_id, period_id=period_id, limit=5),
    }


def top_observation_tags_for_student(*, student_id: int, period_id: int | None = None, limit: int = 5):
    qs = Observation.objects.filter(student_id=student_id, tags__active=True)
    if period_id:
        qs = qs.filter(period_id=period_id)
    rows = qs.values("tags__name").annotate(n=Count("id")).order_by("-n", "tags__name")[:limit]
    return [(r["tags__name"], r["n"]) for r in rows]


def open_items_dashboard(*, user) -> Dict[str, Any]:
    """
    Tarjetas de tablero: totales abiertos, seguimientos vencidos, acciones de hoy.
    (Filtradas por visibilidad si no es staff).
    """
    vis_filter = Q()
    if not getattr(user, "is_staff", False):
        vis_filter = Q(observation__visibility_scope__in=("EQUIPO_CURSO", "INTERNAL"))

    return {
        "observaciones_abiertas": Observation.objects.exclude(status="CERRADA").filter(
            vis_filter if vis_filter else Q()
        ).count(),
        "seguimientos_vencidos": FollowUp.objects.overdue().filter(vis_filter if vis_filter else Q()).count(),
        "acciones_hoy": Action.objects.due_today().filter(vis_filter if vis_filter else Q()).count(),
    }
