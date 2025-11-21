from __future__ import annotations

import csv
from io import StringIO

from django.contrib import admin, messages
from django.db import transaction
from django.http import HttpResponse

from .models.domain import Enrollment, EnrollmentMovement, WithdrawalReason
from .services import commands as cmd


# ============================
# Inlines
# ============================
class EnrollmentMovementInline(admin.TabularInline):
    model = EnrollmentMovement
    extra = 0
    can_delete = False
    fields = ("movement_type", "happened_at", "from_course", "to_course", "actor", "notes")
    readonly_fields = ("movement_type", "happened_at", "from_course", "to_course", "actor", "notes")
    ordering = ("-happened_at",)


# ============================
# Enrollment
# ============================
@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "student",
        "course",
        "start_date",
        "end_date",
        "is_active",
        "created_at",
    )
    list_filter = (
        "is_active",
        "course__period",
        "course__grade",
        "course",
        "start_date",
        "end_date",
    )
    search_fields = (
        "student__first_name",
        "student__last_name",
        "student__middle_name",
        "student__rut",
        "course__alias",
        "course__section",
        "course__period__name",
    )
    autocomplete_fields = ("student", "course")
    date_hierarchy = "start_date"
    ordering = ("-start_date", "-id")
    readonly_fields = ("created_at", "updated_at")
    inlines = [EnrollmentMovementInline]

    actions = ["finalizar_hoy", "exportar_csv"]

    @admin.action(description="Finalizar hoy (motivo opcional por código en acción masiva)")
    def finalizar_hoy(self, request, queryset):
        """
        Finaliza las matrículas seleccionadas con fecha de hoy.
        Usa WithdrawalReason (por código) si el admin incluyó 'reason' en request.POST (opcional).
        """
        reason_code = request.POST.get("reason") or None
        reason_obj = None
        if reason_code:
            reason_obj = WithdrawalReason.objects.filter(code=reason_code, active=True).first()

        ok, err = 0, 0
        with transaction.atomic():
            for enr in queryset.select_related("student", "course").all():
                res = cmd.end_enrollment(
                    enrollment=enr.id,
                    end_date=None, 
                    reason=reason_obj.code if reason_obj else None,
                    actor=request.user,
                    notes="AdminAction: finalizar_hoy",
                )
                if res.ok:
                    ok += 1
                else:
                    err += 1
        if ok:
            messages.success(request, f"{ok} matrícula(s) finalizadas.")
        if err:
            messages.warning(request, f"{err} matrícula(s) no pudieron finalizarse.")

    @admin.action(description="Exportar CSV")
    def exportar_csv(self, request, queryset):
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(
            [
                "id",
                "student_id",
                "student_full_name",
                "student_rut",
                "course_id",
                "course_label",
                "period",
                "start_date",
                "end_date",
                "is_active",
            ]
        )
        for e in queryset.select_related("student", "course", "course__period"):
            w.writerow(
                [
                    e.id,
                    e.student_id,
                    getattr(e.student, "full_name", str(e.student)),
                    getattr(e.student, "rut", "") or "",
                    e.course_id,
                    getattr(e.course, "name", str(e.course)),
                    e.course.period.name if e.course_id else "",
                    e.start_date.isoformat() if e.start_date else "",
                    e.end_date.isoformat() if e.end_date else "",
                    "yes" if e.is_active else "no",
                ]
            )
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="enrollments.csv"'
        return resp


# ============================
# EnrollmentMovement
# ============================
@admin.register(EnrollmentMovement)
class EnrollmentMovementAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "movement_type",
        "enrollment",
        "student_name",
        "from_course",
        "to_course",
        "happened_at",
        "actor",
    )
    list_filter = ("movement_type", "happened_at", "enrollment__course__period")
    search_fields = (
        "enrollment__student__first_name",
        "enrollment__student__last_name",
        "enrollment__student__middle_name",
        "enrollment__student__rut",
        "from_course__alias",
        "to_course__alias",
    )
    autocomplete_fields = ("enrollment", "from_course", "to_course", "actor")
    ordering = ("-happened_at", "-id")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Estudiante")
    def student_name(self, obj):
        s = getattr(obj.enrollment, "student", None)
        return getattr(s, "full_name", str(s)) if s else "-"


# ============================
# WithdrawalReason
# ============================
@admin.register(WithdrawalReason)
class WithdrawalReasonAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "active", "created_at")
    list_filter = ("active",)
    search_fields = ("code", "name")
    ordering = ("-active", "name")
    readonly_fields = ("created_at", "updated_at")

    actions = ["activar", "desactivar", "exportar_csv"]

    @admin.action(description="Activar seleccionados")
    def activar(self, request, queryset):
        updated = queryset.update(active=True)
        messages.success(request, f"{updated} motivo(s) activado(s).")

    @admin.action(description="Desactivar seleccionados")
    def desactivar(self, request, queryset):
        updated = queryset.update(active=False)
        messages.warning(request, f"{updated} motivo(s) desactivado(s).")

    @admin.action(description="Exportar CSV")
    def exportar_csv(self, request, queryset):
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "code", "name", "active"])
        for r in queryset:
            w.writerow([r.id, r.code, r.name, "yes" if r.active else "no"])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="withdrawal_reasons.csv"'
        return resp
