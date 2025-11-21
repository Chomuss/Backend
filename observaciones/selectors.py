from __future__ import annotations

from typing import Any, Iterable, Optional

from django.db.models import Count, Prefetch, Q

from .models.domain import (
    Observation,
    ObservationAttachment,
    ObservationTag,
    FollowUp,
    Action,
    RiskSnapshot,
)
from .models.managers import (
    SCOPE_EQUIPO_CURSO,
    SCOPE_INTERNAL,
)


# ======================================================
# Selectors de Observaciones
# ======================================================
def get_observation_detail(pk: int, *, for_user: Any | None = None) -> Observation | None:
    """
    Retorna una observación con prefetch de relaciones comunes.
    Filtra por visibilidad básica si se pasa for_user (docente/gestor).
    """
    qs = (
        Observation.objects.select_related("student", "period", "course", "author", "assigned_to")
        .prefetch_related(
            "tags",
            "watchers",
            Prefetch("attachments", queryset=ObservationAttachment.objects.order_by("-created_at")),
            Prefetch("followups", queryset=FollowUp.objects.order_by("-created_at")),
            Prefetch("actions", queryset=Action.objects.order_by("-created_at")),
        )
    )
    if for_user and not getattr(for_user, "is_staff", False):
        qs = qs.filter(Q(visibility_scope=SCOPE_EQUIPO_CURSO) | Q(visibility_scope=SCOPE_INTERNAL))
    return qs.filter(pk=pk).first()


def list_observations_for_user(
    *,
    user: Any,
    student: Optional[int] = None,
    period: Optional[int] = None,
    course: Optional[int] = None,
    status: Optional[str] = None,
    tag_slugs: Iterable[str] = (),
    search: Optional[str] = None,
):
    """
    Listado con filtros comunes y reglas sencillas de visibilidad.
    """
    qs = Observation.objects.select_related("student", "period", "course", "author", "assigned_to")

    if not getattr(user, "is_staff", False):
        qs = qs.filter(Q(visibility_scope=SCOPE_EQUIPO_CURSO) | Q(visibility_scope=SCOPE_INTERNAL))

    if student:
        qs = qs.filter(student_id=student)
    if period:
        qs = qs.filter(period_id=period)
    if course:
        qs = qs.filter(course_id=course)
    if status:
        qs = qs.filter(status=status)
    if tag_slugs:
        qs = qs.filter(tags__slug__in=list(tag_slugs))

    if search:
        qs = qs.filter(
            Q(title__icontains=search) | Q(summary__icontains=search) | Q(author__username__icontains=search)
        )

    return qs.distinct().order_by("-occurred_at", "-id")


def list_overdue_followups(*, user: Any):
    qs = FollowUp.objects.select_related("observation", "responsible")
    if not getattr(user, "is_staff", False):
        qs = qs.filter(observation__visibility_scope__in=(SCOPE_EQUIPO_CURSO, SCOPE_INTERNAL))
    return qs.overdue().order_by("due_at")


def list_due_today_actions(*, user: Any):
    qs = Action.objects.select_related("observation", "responsible")
    if not getattr(user, "is_staff", False):
        qs = qs.filter(observation__visibility_scope__in=(SCOPE_EQUIPO_CURSO, SCOPE_INTERNAL))
    return qs.due_today().order_by("due_at")


def list_tags_with_usage():
    return ObservationTag.objects.filter(active=True).annotate(usage=Count("observations")).order_by("-usage", "name")


def get_risk_snapshots(*, student: Optional[int] = None, period: Optional[int] = None):
    qs = RiskSnapshot.objects.select_related("student", "period")
    if student:
        qs = qs.filter(student_id=student)
    if period:
        qs = qs.filter(period_id=period)
    return qs.order_by("-updated_at")
