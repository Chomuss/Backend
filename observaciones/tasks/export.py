from __future__ import annotations

import csv
import io
import logging
from datetime import timedelta
from pathlib import Path
from typing import Iterable

from django.conf import settings
from django.core.mail import EmailMessage
from django.db.models import QuerySet
from django.utils import timezone

from celery import shared_task

from ..models.domain import Observation, FollowUp, Action

logger = logging.getLogger(__name__)


# ======================================================
# Helpers
# ======================================================
def _now():
    return timezone.now()


def _exports_dir() -> Path:
    base = Path(getattr(settings, "MEDIA_ROOT", "media")) / "exports" / "observaciones"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _write_csv(filepath: Path, headers: list[str], rows: Iterable[Iterable]):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    data = "\ufeff" + buf.getvalue()
    filepath.write_text(data, encoding="utf-8")


def _maybe_send_email(filepath: Path, subject: str, to: list[str] | None = None):
    if not to:
        return
    try:
        email = EmailMessage(
            subject=subject,
            body=f"Se adjunta exportación: {filepath.name}",
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@example.com"),
            to=to,
        )
        email.attach_file(str(filepath))
        email.send(fail_silently=True)
        logger.info("[OBS/EXPORT] Enviado '%s' a %s", filepath.name, to)
    except Exception as e:
        logger.exception("[OBS/EXPORT] Error enviando correo: %s", e)


# ======================================================
# Exports
# ======================================================
def export_observations_csv(
    qs: QuerySet[Observation],
    filename: str | None = None,
) -> Path:
    ts = _now().strftime("%Y%m%d_%H%M")
    filename = filename or f"observaciones_{ts}.csv"
    path = _exports_dir() / filename

    headers = [
        "id",
        "student_id",
        "student",
        "period_id",
        "course_id",
        "type",
        "status",
        "severity",
        "title",
        "occurred_at",
        "assigned_to_id",
        "shared_with_guardians",
        "created_at",
        "updated_at",
        "tags",
    ]

    rows = []
    qs = (
        qs.select_related("student", "period", "course", "assigned_to")
          .prefetch_related("tags")
          .order_by("-created_at")
    )
    for o in qs:
        tags = ", ".join(o.tags.values_list("slug", flat=True))
        rows.append(
            [
                o.id,
                getattr(o, "student_id", None),
                str(getattr(o, "student", "") or ""),
                getattr(o, "period_id", None),
                getattr(o, "course_id", None),
                o.type,
                o.status,
                o.severity,
                o.title,
                o.occurred_at.strftime("%Y-%m-%d %H:%M") if o.occurred_at else "",
                getattr(o, "assigned_to_id", None),
                "1" if o.shared_with_guardians else "0",
                o.created_at.strftime("%Y-%m-%d %H:%M"),
                o.updated_at.strftime("%Y-%m-%d %H:%M"),
                tags,
            ]
        )

    _write_csv(path, headers, rows)
    logger.info("[OBS/EXPORT] Observaciones exportadas → %s", path)
    return path


def export_followups_csv(qs: QuerySet[FollowUp], filename: str | None = None) -> Path:
    ts = _now().strftime("%Y%m%d_%H%M")
    filename = filename or f"seguimientos_{ts}.csv"
    path = _exports_dir() / filename

    headers = [
        "id",
        "observation_id",
        "title",
        "status",
        "responsible_id",
        "due_at",
        "completed_at",
        "created_at",
        "updated_at",
    ]

    rows = []
    qs = qs.select_related("observation", "responsible").order_by("-created_at")
    for f in qs:
        rows.append(
            [
                f.id,
                f.observation_id,
                f.title,
                f.status,
                getattr(f, "responsible_id", None),
                f.due_at.strftime("%Y-%m-%d %H:%M") if f.due_at else "",
                f.completed_at.strftime("%Y-%m-%d %H:%M") if f.completed_at else "",
                f.created_at.strftime("%Y-%m-%d %H:%M"),
                f.updated_at.strftime("%Y-%m-%d %H:%M"),
            ]
        )
    _write_csv(path, headers, rows)
    logger.info("[OBS/EXPORT] Seguimientos exportados → %s", path)
    return path


def export_actions_csv(qs: QuerySet[Action], filename: str | None = None) -> Path:
    ts = _now().strftime("%Y%m%d_%H%M")
    filename = filename or f"acciones_{ts}.csv"
    path = _exports_dir() / filename

    headers = [
        "id",
        "observation_id",
        "type",
        "description",
        "responsible_id",
        "due_at",
        "compliance",
        "fulfilled_at",
        "created_at",
        "updated_at",
    ]

    rows = []
    qs = qs.select_related("observation", "responsible").order_by("-created_at")
    for a in qs:
        rows.append(
            [
                a.id,
                a.observation_id,
                a.type,
                (a.description or "").replace("\n", " ")[:240],
                getattr(a, "responsible_id", None),
                a.due_at.strftime("%Y-%m-%d %H:%M") if a.due_at else "",
                a.compliance,
                a.fulfilled_at.strftime("%Y-%m-%d %H:%M") if a.fulfilled_at else "",
                a.created_at.strftime("%Y-%m-%d %H:%M"),
                a.updated_at.strftime("%Y-%m-%d %H:%M"),
            ]
        )
    _write_csv(path, headers, rows)
    logger.info("[OBS/EXPORT] Acciones exportadas → %s", path)
    return path


# ======================================================
# Tareas programables
# ======================================================
@shared_task(name="observaciones.export.nightly")
def nightly_observations_export(email_to: list[str] | None = None):
    """
    Exporta observaciones del día y, opcionalmente, las envía por correo.
    """
    now = _now()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)

    qs_obs = Observation.objects.filter(created_at__gte=start, created_at__lt=end)
    qs_fup = FollowUp.objects.filter(created_at__gte=start, created_at__lt=end)
    qs_act = Action.objects.filter(created_at__gte=start, created_at__lt=end)

    p1 = export_observations_csv(qs_obs, filename=f"observaciones_{start:%Y%m%d}.csv")
    p2 = export_followups_csv(qs_fup, filename=f"seguimientos_{start:%Y%m%d}.csv")
    p3 = export_actions_csv(qs_act, filename=f"acciones_{start:%Y%m%d}.csv")

    if email_to:
        _maybe_send_email(p1, "[Observaciones] Export diario – Observaciones", email_to)
        _maybe_send_email(p2, "[Observaciones] Export diario – Seguimientos", email_to)
        _maybe_send_email(p3, "[Observaciones] Export diario – Acciones", email_to)

    return {"observations": qs_obs.count(), "followups": qs_fup.count(), "actions": qs_act.count()}
