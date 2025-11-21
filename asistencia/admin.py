from __future__ import annotations

import csv
import io
from typing import Iterable

from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils import timezone
from django.utils.encoding import smart_str
from django.utils.timezone import localtime

from .models.domain import (
    AttendanceJustification,
    AttendanceRecord,
    AttendanceSession,
    AttendanceStatus,
)
from .models.domain import AttendanceSummary


# ======================================================
# Inlines
# ======================================================
class AttendanceRecordInline(admin.TabularInline):
    model = AttendanceRecord
    extra = 0
    fields = (
        "student",
        "status",
        "minutes_late",
        "justification",
        "notes",
        "created_at",
        "updated_at",
    )
    readonly_fields = ("created_at", "updated_at")

    def has_add_permission(self, request, obj=None):
        return bool(obj and not obj.is_closed)

    def has_change_permission(self, request, obj=None):
        return bool(obj and not obj.is_closed)

    def has_delete_permission(self, request, obj=None):
        return bool(obj and not obj.is_closed)


# ======================================================
# Helpers de exportación
# ======================================================
def _stream_csv(filename: str, header: Iterable[str], rows: Iterable[Iterable[str]]) -> HttpResponse:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        w.writerow(r)
    resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


# ======================================================
# AttendanceSession
# ======================================================
@admin.register(AttendanceSession)
class AttendanceSessionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "period",
        "course_subject",
        "date",
        "ref",
        "planned_students",
        "taken_by",
        "is_closed",
        "closed_at",
    )
    list_filter = ("is_closed", "period", ("date", admin.DateFieldListFilter))
    search_fields = (
        "notes",
        "block_code",
        "course_subject__course__section",
        "course_subject__subject__name",
    )
    readonly_fields = ("closed_at", "created_at", "updated_at")
    inlines = [AttendanceRecordInline]
    actions = ["cerrar_sesiones", "exportar_csv"]
    ordering = ("-date",)

    @admin.display(description="Ref")
    def ref(self, obj: AttendanceSession) -> str:
        return obj.block_code or (
            f"{obj.start_time}-{obj.end_time}" if obj.start_time and obj.end_time else "—"
        )

    @admin.action(description="Cerrar sesiones seleccionadas")
    def cerrar_sesiones(self, request, queryset):
        cerradas = 0
        for s in queryset:
            if not s.is_closed:
                s.close(by_user=request.user)
                cerradas += 1
        msg = f"{cerradas} sesión(es) cerrada(s)." if cerradas else "No había sesiones abiertas."
        self.message_user(request, msg, level=messages.SUCCESS if cerradas else messages.INFO)

    @admin.action(description="Exportar registros como CSV")
    def exportar_csv(self, request, queryset):
        qs = (
            AttendanceRecord.objects.filter(session__in=queryset)
            .select_related(
                "session",
                "session__course_subject__course",
                "session__course_subject__subject",
                "student",
                "session__taken_by",
            )
            .order_by("session__date", "student_id")
        )
        header = [
            "session_id",
            "fecha",
            "curso",
            "asignatura",
            "student_id",
            "estudiante",
            "estado",
            "min_atraso",
            "docente",
            "cerrada",
            "actualizado_en",
        ]
        rows = (
            [
                r.session_id,
                r.session.date.isoformat(),
                smart_str(r.session.course_subject.course),
                smart_str(r.session.course_subject.subject),
                r.student_id,
                smart_str(r.student),
                r.get_status_display(),
                r.minutes_late,
                smart_str(r.session.taken_by or "—"),
                "Sí" if r.session.is_closed else "No",
                localtime(r.updated_at).strftime("%Y-%m-%d %H:%M"),
            ]
            for r in qs
        )
        filename = f"asistencia_sesiones_{timezone.now():%Y%m%d_%H%M}.csv"
        return _stream_csv(filename, header, rows)


# ======================================================
# AttendanceRecord
# ======================================================
@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "session",
        "student",
        "status",
        "minutes_late",
        "justification",
        "created_at",
        "updated_at",
    )
    list_filter = (
        "status",
        "session__course_subject__subject",
        ("session__date", admin.DateFieldListFilter),
        "session__is_closed",
    )
    search_fields = ("student__first_name", "student__last_name", "notes")
    readonly_fields = ("created_at", "updated_at")
    actions = ["marcar_presentes", "marcar_ausentes", "exportar_csv"]
    ordering = ("session__date", "student_id")

    @admin.action(description="Marcar como PRESENTE")
    def marcar_presentes(self, request, queryset):
        updated = queryset.update(status=AttendanceStatus.PRESENTE, minutes_late=0)
        self.message_user(request, f"{updated} registro(s) actualizados a PRES.", messages.SUCCESS)

    @admin.action(description="Marcar como AUSENTE")
    def marcar_ausentes(self, request, queryset):
        updated = queryset.update(status=AttendanceStatus.AUSENTE, minutes_late=0, justification=None)
        self.message_user(request, f"{updated} registro(s) actualizados a AUS.", messages.WARNING)

    @admin.action(description="Exportar como CSV")
    def exportar_csv(self, request, queryset):
        qs = queryset.select_related(
            "session",
            "session__course_subject__course",
            "session__course_subject__subject",
            "student",
        )
        header = [
            "record_id",
            "session_id",
            "fecha",
            "curso",
            "asignatura",
            "student_id",
            "estudiante",
            "estado",
            "min_atraso",
            "notas",
            "actualizado_en",
        ]
        rows = (
            [
                r.id,
                r.session_id,
                r.session.date.isoformat(),
                smart_str(r.session.course_subject.course),
                smart_str(r.session.course_subject.subject),
                r.student_id,
                smart_str(r.student),
                r.get_status_display(),
                r.minutes_late,
                smart_str(r.notes or ""),
                localtime(r.updated_at).strftime("%Y-%m-%d %H:%M"),
            ]
            for r in qs
        )
        filename = f"attendance_records_{timezone.now():%Y%m%d_%H%M}.csv"
        return _stream_csv(filename, header, rows)


# ======================================================
# AttendanceJustification
# ======================================================
@admin.register(AttendanceJustification)
class AttendanceJustificationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "student",
        "date",
        "session",
        "category",
        "status",
        "decided_by",
        "decided_at",
    )
    list_filter = ("status", "category", ("date", admin.DateFieldListFilter))
    search_fields = ("reason", "decision_notes", "student__first_name", "student__last_name")
    readonly_fields = ("created_at", "updated_at", "decided_by", "decided_at")
    actions = ["aprobar", "rechazar", "anular"]
    ordering = ("-created_at",)

    @admin.action(description="Aprobar seleccionadas")
    def aprobar(self, request, queryset):
        from .services import commands as cmd

        count = 0
        for j in queryset.exclude(status="APR"):
            res = cmd.decide_justification(j.id, decision="approve", notes="", by_user=request.user)
            if res.ok:
                count += 1
        self.message_user(request, f"{count} justificación(es) aprobada(s).", messages.SUCCESS)

    @admin.action(description="Rechazar seleccionadas")
    def rechazar(self, request, queryset):
        from .services import commands as cmd

        count = 0
        for j in queryset.exclude(status="REC"):
            res = cmd.decide_justification(j.id, decision="reject", notes="", by_user=request.user)
            if res.ok:
                count += 1
        self.message_user(request, f"{count} justificación(es) rechazada(s).", messages.WARNING)

    @admin.action(description="Anular seleccionadas")
    def anular(self, request, queryset):
        from .services import commands as cmd

        count = 0
        for j in queryset.exclude(status="ANU"):
            res = cmd.decide_justification(j.id, decision="annul", notes="", by_user=request.user)
            if res.ok:
                count += 1
        self.message_user(request, f"{count} justificación(es) anulada(s).", messages.INFO)


# ======================================================
# AttendanceSummary
# ======================================================
@admin.register(AttendanceSummary)
class AttendanceSummaryAdmin(admin.ModelAdmin):
    list_display = (
        "student",
        "course_subject",
        "period",
        "total",
        "presentes",
        "ausentes",
        "justificadas",
        "atrasos",
        "actualizado_en",
    )
    list_filter = ("period", "course_subject__course__grade", "course_subject__subject")
    search_fields = ("student__first_name", "student__last_name", "course_subject__subject__name")
    readonly_fields = ("actualizado_en",)
    actions = ["exportar_csv"]
    ordering = ("student__last_name",)

    @admin.action(description="Exportar como CSV")
    def exportar_csv(self, request, queryset):
        header = [
            "estudiante",
            "curso_asignatura",
            "periodo",
            "total",
            "presentes",
            "ausentes",
            "justificadas",
            "atrasos",
            "actualizado_en",
        ]
        rows = (
            [
                smart_str(s.student),
                smart_str(s.course_subject),
                smart_str(s.period),
                s.total,
                s.presentes,
                s.ausentes,
                s.justificadas,
                s.atrasos,
                localtime(s.actualizado_en).strftime("%Y-%m-%d %H:%M"),
            ]
            for s in queryset.select_related("student", "course_subject", "period")
        )
        filename = f"attendance_summary_{timezone.now():%Y%m%d_%H%M}.csv"
        return _stream_csv(filename, header, rows)
