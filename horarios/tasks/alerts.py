from __future__ import annotations

import csv
import io
import logging
from datetime import date, timedelta

from django.apps import apps
from django.conf import settings
from django.db import models
from django.utils.timezone import localdate

from ..models.domain import TimetableEntry, TimetableException

logger = logging.getLogger(__name__)

try: 
    from celery import shared_task
except Exception:  
    def shared_task(*d, **kw):
        def inner(fn):
            return fn
        return inner


# ======================================================
# Helpers
# ======================================================
def _maybe_queue_email(to_user, subject: str, body: str, *, attachment_name: str | None = None, attachment_bytes: bytes | None = None):
    """
    Si existe la app 'comunicaciones', genera un Outbox.
    Si no, hace log.
    """
    try:
        if apps.is_installed("comunicaciones"):
            Outbox = apps.get_model("comunicaciones", "Outbox")
            payload = {"to_user_id": getattr(to_user, "id", None), "subject": subject, "body": body}
            if attachment_bytes and attachment_name:
                try:
                    Attachment = apps.get_model("comunicaciones", "OutboxAttachment")
                    out = Outbox.objects.create(**payload)
                    Attachment.objects.create(
                        outbox=out, filename=attachment_name, content=attachment_bytes, mimetype="text/csv"
                    )
                    return
                except Exception:
                    pass
            Outbox.objects.create(**payload)
            return
    except Exception as e:
        logger.debug("[HORARIOS] No se pudo encolar Outbox: %s", e)

    # Fallback
    logger.info("[HORARIOS][EMAIL FAKE] To=%s | %s\n%s", getattr(to_user, "username", None), subject, body[:300])


def _teacher_queryset():
    """
    Devuelve usuarios que son docentes según TeacherAssignment si existe.
    Si no existe, devuelve staff para demo.
    """
    try:
        from academico.models import TeacherAssignment
        User = apps.get_model(settings.AUTH_USER_MODEL.split(".")[0], settings.AUTH_USER_MODEL.split(".")[1])
        teacher_ids = (
            TeacherAssignment.objects.values_list("teacher_id", flat=True).distinct()
        )
        return User.objects.filter(id__in=list(teacher_ids))
    except Exception:
        User = apps.get_model(settings.AUTH_USER_MODEL.split(".")[0], settings.AUTH_USER_MODEL.split(".")[1])
        return User.objects.filter(is_staff=True)


def _build_teacher_csv(teacher_id: int, d: date) -> bytes:
    """
    Genera CSV con el horario del docente para la fecha dada (considera excepciones del día).
    """
    dow = d.isoweekday()
    entries = (
        TimetableEntry.objects.select_related("block", "room", "course_subject", "course_subject__course", "course_subject__subject")
        .filter(teacher_id=teacher_id, day_of_week=dow, is_active=True)
        .order_by("block__start_time")
    )
    exceptions = {
        e.timetable_id: e
        for e in TimetableException.objects.filter(date=d, timetable_id__in=entries.values_list("id", flat=True))
    }

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["time", "course", "subject", "room", "action", "notes"])
    for e in entries:
        action = ""
        room = e.room.code if e.room_id else "-"
        if e.id in exceptions:
            ex = exceptions[e.id]
            action = ex.action
            if ex.action == "ROOM" and ex.new_room_id and ex.new_room:
                room = ex.new_room.code
        course_label = getattr(e.course_subject.course, "label", f"Course#{e.course_subject.course_id}")
        subject_name = getattr(e.course_subject.subject, "name", f"Subject#{e.course_subject.subject_id}")
        w.writerow([str(e.block.start_time)[:5] + "-" + str(e.block.end_time)[:5], course_label, subject_name, room, action, e.notes or ""])

    return ("\ufeff" + buf.getvalue()).encode("utf-8")


# ======================================================
# Tareas
# ======================================================
@shared_task(bind=True, ignore_result=True)
def daily_teacher_digest(self, for_date: str | None = None):
    """
    Envía a cada docente un resumen con su horario del día (CSV adjunto) y excepciones.
    Si no hay app de comunicaciones, se loguea.
    """
    d = localdate() if not for_date else date.fromisoformat(for_date)
    teachers = _teacher_queryset()

    for t in teachers:
        csv_bytes = _build_teacher_csv(getattr(t, "id", 0), d)
        exceptions_today = TimetableException.objects.filter(date=d, timetable__teacher_id=t.id).count()
        subject = f"[Horarios] Tu agenda para hoy {d.isoformat()} ({exceptions_today} cambios)"
        body = (
            f"Hola {getattr(t, 'get_full_name', lambda: t.username)()}:\n\n"
            f"Te enviamos tu agenda del día {d:%d-%m-%Y}. Hay {exceptions_today} excepción(es) registrada(s).\n"
            f"— Equipo de Horarios"
        )
        _maybe_queue_email(t, subject, body, attachment_name=f"horario_{t.id}_{d.isoformat()}.csv", attachment_bytes=csv_bytes)

    logger.info("[HORARIOS] daily_teacher_digest enviado a %s docentes", teachers.count())


@shared_task(bind=True, ignore_result=True)
def daily_free_rooms(self, for_date: str | None = None):
    """
    Reporte simple de salas libres por bloque (para administración).
    """
    d = localdate() if not for_date else date.fromisoformat(for_date)
    dow = d.isoweekday()

    used = (
        TimetableEntry.objects.filter(day_of_week=dow, is_active=True, room_id__isnull=False)
        .values("block_id")
        .annotate(room_ids=models.ArrayAgg("room_id", distinct=True))
    )
    used_map = {row["block_id"]: set(row["room_ids"] or []) for row in used}

    from ..models.domain import Room, BlockDefinition
    rooms = list(Room.objects.filter(is_active=True).values_list("id", "code"))
    blocks = BlockDefinition.objects.filter(is_active=True).order_by("start_time")

    lines = []
    for b in blocks:
        occupied = used_map.get(b.id, set())
        free = [code for rid, code in rooms if rid not in occupied]
        lines.append(f"{str(b.start_time)[:5]}-{str(b.end_time)[:5]}: {', '.join(free) if free else '(sin salas)'}")

    body = "Salas libres por bloque para hoy:\n\n" + "\n".join(lines)
    # Enviamos a staff (o log)
    try:
        User = apps.get_model(settings.AUTH_USER_MODEL.split(".")[0], settings.AUTH_USER_MODEL.split(".")[1])
        admins = User.objects.filter(is_staff=True)
        for u in admins:
            _maybe_queue_email(u, f"[Horarios] Salas libres {d.isoformat()}", body)
    except Exception:
        logger.info("[HORARIOS] Salas libres %s\n%s", d.isoformat(), body)

    logger.info("[HORARIOS] daily_free_rooms ejecutado para %s", d.isoformat())


@shared_task(bind=True, ignore_result=True)
def weekly_conflict_report(self, week_start: str | None = None):
    """
    Informe semanal de posibles conflictos en la grilla (docente/sala).
    Sólo loguea y/o envía a staff.
    """
    d0 = date.fromisoformat(week_start) if week_start else localdate()
    d0 = d0 - timedelta(days=d0.weekday())
    entries = (
        TimetableEntry.objects.filter(is_active=True)
        .values("id", "period_id", "day_of_week", "block_id", "teacher_id", "room_id")
    )

    from collections import defaultdict
    teacher_key = defaultdict(list)
    room_key = defaultdict(list)

    for e in entries:
        key = (e["period_id"], e["day_of_week"], e["block_id"])
        if e["teacher_id"]:
            teacher_key[(key, e["teacher_id"])].append(e["id"])
        if e["room_id"]:
            room_key[(key, e["room_id"])].append(e["id"])

    col_teacher = {k: v for k, v in teacher_key.items() if len(v) > 1}
    col_room = {k: v for k, v in room_key.items() if len(v) > 1}

    lines = ["Conflictos detectados:"]
    for (_, teacher_id), ids in col_teacher.items():
        lines.append(f"- Docente {teacher_id} colisión en entries {ids}")
    for (_, room_id), ids in col_room.items():
        lines.append(f"- Sala {room_id} colisión en entries {ids}")

    report = "\n".join(lines) if (col_teacher or col_room) else "Sin conflictos detectados."

    try:
        User = apps.get_model(settings.AUTH_USER_MODEL.split(".")[0], settings.AUTH_USER_MODEL.split(".")[1])
        admins = User.objects.filter(is_staff=True)
        for u in admins:
            _maybe_queue_email(u, f"[Horarios] Conflictos semana {d0:%Y-%m-%d}", report)
    except Exception:
        logger.info("[HORARIOS] Weekly conflict report %s\n%s", d0.isoformat(), report)
