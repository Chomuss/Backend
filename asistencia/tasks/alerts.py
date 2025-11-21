from __future__ import annotations

from datetime import timedelta

from celery import shared_task
from django.utils import timezone
from django.db.models import Count
from ..models.domain import AttendanceRecord, AttendanceStatus


try:
    from notificaciones.models.domain import Notification  
except Exception: 
    Notification = None 


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def alert_recurrent_absence_task(self, window_days: int = 7, min_absences: int = 3) -> dict:
    """
    Alerta por ausentismo recurrente en la ventana indicada.
    """
    end = timezone.localdate()
    start = end - timedelta(days=window_days)

    agg = (
        AttendanceRecord.objects.filter(
            status=AttendanceStatus.AUSENTE, session__date__range=(start, end)
        )
        .values("student_id")
        .annotate(n=Count("id"))
        .filter(n__gte=min_absences)
    )

    total_alerts = 0
    for row in agg:
        student_id = row["student_id"]
        total_alerts += 1
        if Notification:
            Notification.objects.create(
                recipient=None,
                title="Alerta de ausentismo",
                message=f"Alumno {student_id} con {row['n']} ausencias en {window_days} días.",
                category="ASISTENCIA",
            )
        else:
            print(f"[ALERT] Student {student_id}: {row['n']} AUS in {window_days} days.")

    return {"alerts": total_alerts, "window_days": window_days, "min_absences": min_absences}


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def alert_unclosed_sessions_task(self, older_than_days: int = 1) -> dict:
    """
    Detecta sesiones sin cerrar con antigüedad mayor al umbral.
    """
    limit = timezone.localdate() - timedelta(days=older_than_days)
    qs = AttendanceRecord.objects.filter(session__is_closed=False, session__date__lte=limit).values(
        "session_id"
    ).distinct()
    count = qs.count()
    if count:
        print(f"[ALERT] {count} sesiones abiertas con fecha <= {limit}.")
    return {"open_sessions": count, "limit_date": str(limit)}
