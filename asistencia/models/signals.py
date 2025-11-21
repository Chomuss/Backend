from __future__ import annotations

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone

from matriculas.models.domain import Enrollment
from models.domain import AttendanceJustification, AttendanceRecord, AttendanceSession, AttendanceStatus, AttendanceSummary


# ======================================================
# Helpers
# ======================================================
def _recalc_summary_for(student_id: int, course_subject_id: int, period_id: int) -> None:
    """
    Recalcula el resumen (AttendanceSummary) para un estudiante en un curso–asignatura y período.
    """
    qs = AttendanceRecord.objects.filter(
        session__course_subject_id=course_subject_id,
        session__period_id=period_id,
        student_id=student_id,
    )
    total = qs.count()
    presentes = qs.filter(status=AttendanceStatus.PRESENTE).count()
    ausentes = qs.filter(status=AttendanceStatus.AUSENTE).count()
    justificadas = qs.filter(status=AttendanceStatus.JUSTIFICADA).count()
    atrasos = qs.filter(status=AttendanceStatus.ATRASO).count()

    summary, _ = AttendanceSummary.objects.get_or_create(
        student_id=student_id, course_subject_id=course_subject_id, period_id=period_id
    )
    summary.total = total
    summary.presentes = presentes
    summary.ausentes = ausentes
    summary.justificadas = justificadas
    summary.atrasos = atrasos
    summary.actualizado_en = timezone.now()
    summary.save(update_fields=["total", "presentes", "ausentes", "justificadas", "atrasos", "actualizado_en"])


def _recalc_planned_students(session: AttendanceSession) -> None:
    """
    Recalcula planned_students en base a matrículas activas del curso en la fecha de la sesión.
    """
    date = session.date
    course = session.course_subject.course
    active = Enrollment.objects.filter(
        course=course,
        start_date__lte=date,
    ).filter(end_date__isnull=True) | Enrollment.objects.filter(
        course=course, start_date__lte=date, end_date__gte=date
    )
    session.planned_students = active.count()
    session.save(update_fields=["planned_students"])


# ======================================================
# Recalcular summary tras crear/editar/borrar registros
# ======================================================
@receiver(post_save, sender=AttendanceRecord)
def recalc_summary_on_save(sender, instance: AttendanceRecord, **kwargs):
    s = instance.session
    _recalc_summary_for(instance.student_id, s.course_subject_id, s.period_id)


@receiver(post_delete, sender=AttendanceRecord)
def recalc_summary_on_delete(sender, instance: AttendanceRecord, **kwargs):
    s = instance.session
    _recalc_summary_for(instance.student_id, s.course_subject_id, s.period_id)


# ======================================================
# Ajustar summary al cambiar estado de justificación
# ======================================================
@receiver(post_save, sender=AttendanceJustification)
def recalc_summary_on_justification(sender, instance: AttendanceJustification, **kwargs):
    """
    Si cambió un estado de justificación, afectará potencialmente registros del mismo día/sesión.
    Recalcular summaries de ese estudiante para todas las sesiones del día/sesión.
    """
    qs = AttendanceRecord.objects.filter(
        student_id=instance.student_id,
        session__date=instance.date,
    ).values_list("session__course_subject_id", "session__period_id").distinct()

    for course_subject_id, period_id in qs:
        _recalc_summary_for(instance.student_id, course_subject_id, period_id)


# ======================================================
# Recalcular planned_students al crear/editar sesión
# ======================================================
@receiver(post_save, sender=AttendanceSession)
def recalc_planned_on_session_save(sender, instance: AttendanceSession, created, **kwargs):
    _recalc_planned_students(instance)
