from __future__ import annotations

import logging
from collections import defaultdict
from datetime import timedelta
from typing import Iterable

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import models
from django.utils import timezone

from celery import shared_task


from ..models.domain import Observation, FollowUp, Action

logger = logging.getLogger(__name__)
User = get_user_model()


# ======================================================
# Helpers
# ======================================================
def _now():
    return timezone.now()


def _group_by_user(items: Iterable[models.Model], attr: str) -> dict[int, list[models.Model]]:
    grouped: dict[int, list[models.Model]] = defaultdict(list)
    for it in items:
        uid = getattr(it, attr + "_id", None)
        if uid:
            grouped[uid].append(it)
        else:
            try:
                obs = getattr(it, "observation", None)
                if obs and obs.author_id:
                    grouped[obs.author_id].append(it)
            except Exception:
                pass
    return grouped


def _send_email_digest(user: User, subject: str, body: str) -> None: # type: ignore
    if not getattr(user, "email", None):
        logger.info("[OBS/ALERTS] Usuario sin email: %s", user)
        return
    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@example.com")
    try:
        send_mail(subject, body, from_email, [user.email], fail_silently=True)
        logger.info("[OBS/ALERTS] Enviado digest a %s", user.email)
    except Exception as e:
        logger.exception("[OBS/ALERTS] Error enviando email a %s: %s", user, e)


def _render_followups_block(fups: list[FollowUp]) -> str:
    lines = ["\nSeguimientos vencidos:"]
    for f in fups:
        try:
            lines.append(
                f"- FUP#{f.id} · obs={f.observation_id} · '{f.title}' · vencido: {f.due_at:%Y-%m-%d %H:%M}"
            )
        except Exception:
            lines.append(f"- FUP#{f.id}")
    return "\n".join(lines)


def _render_actions_block(acts: list[Action]) -> str:
    lines = ["\nAcciones pendientes vencidas:"]
    for a in acts:
        try:
            lines.append(
                f"- ACT#{a.id} · obs={a.observation_id} · '{(a.description or '')[:40]}' · compromiso: {a.due_at:%Y-%m-%d %H:%M}"
            )
        except Exception:
            lines.append(f"- ACT#{a.id}")
    return "\n".join(lines)


# ======================================================
# Tareas
# ======================================================
@shared_task(name="observaciones.alerts.daily_digest")
def send_daily_overdue_digest():
    """
    Enviar un resumen diario a responsables/autores sobre:
      - FollowUps PENDIENTE con due_at < ahora
      - Actions sin fulfilled_at con due_at < ahora
    """
    now = _now()
    logger.info("[OBS/ALERTS] Generando digest diario…")

    fups = (
        FollowUp.objects.filter(status="PENDIENTE", due_at__lt=now)
        .select_related("responsible", "observation")
        .order_by("due_at")
    )
    acts = (
        Action.objects.filter(fulfilled_at__isnull=True, due_at__lt=now)
        .select_related("responsible", "observation")
        .order_by("due_at")
    )

    fup_by_user = _group_by_user(fups, "responsible")
    act_by_user = _group_by_user(acts, "responsible")

    user_ids = set(fup_by_user.keys()) | set(act_by_user.keys())
    for uid in user_ids:
        try:
            user = User.objects.get(id=uid)
        except User.DoesNotExist:
            continue

        body_parts = [f"Hola {getattr(user, 'first_name', '') or user.username},"]
        if fup_by_user.get(uid):
            body_parts.append(_render_followups_block(fup_by_user[uid]))
        if act_by_user.get(uid):
            body_parts.append(_render_actions_block(act_by_user[uid]))

        body_parts.append("\nGracias.\n— Sistema de Observaciones")

        subject = "[Observaciones] Resumen diario de pendientes vencidos"
        _send_email_digest(user, subject, "\n".join(body_parts))

    logger.info(
        "[OBS/ALERTS] Digest diario completado · followups=%s · actions=%s",
        fups.count(),
        acts.count(),
    )
    return {"followups": fups.count(), "actions": acts.count()}


@shared_task(name="observaciones.alerts.weekly_digest")
def send_weekly_digest():
    """
    Resumen semanal (últimos 7 días): altas y estado abierto por responsable.
    """
    now = _now()
    week_ago = now - timedelta(days=7)
    logger.info("[OBS/ALERTS] Generando digest semanal…")

    # Observaciones creadas en la última semana
    created = (
        Observation.objects.filter(created_at__gte=week_ago)
        .select_related("assigned_to", "author")
        .order_by("-created_at")
    )

    # Abiertas (ABIERTA/EN_GESTION) asignadas
    open_assigned = (
        Observation.objects.filter(status__in=["ABIERTA", "EN_GESTION"], assigned_to__isnull=False)
        .select_related("assigned_to")
        .order_by("assigned_to_id")
    )

    created_by_assignee: dict[int, int] = defaultdict(int)
    for obs in created:
        if obs.assigned_to_id:
            created_by_assignee[obs.assigned_to_id] += 1

    open_by_assignee: dict[int, int] = defaultdict(int)
    for obs in open_assigned:
        open_by_assignee[obs.assigned_to_id] += 1

    for uid, open_cnt in open_by_assignee.items():
        new_cnt = created_by_assignee.get(uid, 0)
        try:
            user = User.objects.get(id=uid)
        except User.DoesNotExist:
            continue
        subject = "[Observaciones] Resumen semanal (asignadas)"
        body = (
            f"Hola {getattr(user, 'first_name', '') or user.username},\n\n"
            f"Ultimos 7 días:\n"
            f"- Observaciones nuevas asignadas: {new_cnt}\n"
            f"- Observaciones abiertas actualmente: {open_cnt}\n\n"
            f"Que tengas una buena semana.\n— Sistema de Observaciones"
        )
        _send_email_digest(user, subject, body)

    logger.info("[OBS/ALERTS] Digest semanal completado.")
    return {"created": created.count(), "open_assigned": open_assigned.count()}
