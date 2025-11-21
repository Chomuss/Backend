from __future__ import annotations

import csv
from io import StringIO

from django import forms
from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils.html import format_html
from django.utils.timezone import localdate

from .services import commands as acad_cmd
from .models.domain import (
    AcademicCalendarEvent,
    AcademicPeriod,
    Course,
    CourseSubject,
    Student,
    Subject,
    TeacherAssignment,
    TeacherRole,
)

try:
    from matriculas.models import Enrollment
    HAS_MATRICULAS = True
except Exception:
    Enrollment = None  # type: ignore
    HAS_MATRICULAS = False


# ======================================================
# Inlines
# ======================================================
class CourseSubjectInline(admin.TabularInline):
    model = CourseSubject
    extra = 0
    autocomplete_fields = ("subject", "teacher")
    fields = ("subject", "teacher", "weekly_hours", "is_elective", "active")
    show_change_link = True


class TeacherAssignmentInline(admin.TabularInline):
    model = TeacherAssignment
    extra = 0
    autocomplete_fields = ("teacher",)
    fields = ("teacher", "role", "start_date", "end_date")
    show_change_link = True


if HAS_MATRICULAS:
    class EnrollmentInline(admin.TabularInline):
        model = Enrollment
        extra = 0
        autocomplete_fields = ("course",)
        fields = ("course", "start_date", "end_date", "is_active", "notes")
        show_change_link = True


# ======================================================
# Formularios auxiliares para acciones en admin
# ======================================================
class RolloverActionForm(forms.Form):
    to_name = forms.CharField(
        required=True,
        label="Nombre nuevo período",
        help_text='Ej.: "2026" o "2026 - Semestre 1"',
    )
    to_start_date = forms.DateField(required=True, label="Inicio")
    to_end_date = forms.DateField(required=True, label="Fin")
    copy_courses = forms.BooleanField(required=False, initial=True, label="Copiar cursos")
    copy_course_subjects = forms.BooleanField(required=False, initial=True, label="Copiar asignaturas de curso")
    carry_teachers = forms.BooleanField(required=False, initial=False, label="Mantener docentes asignados")


class AssignTeacherActionForm(forms.Form):
    teacher_id = forms.IntegerField(required=True, label="Docente ID")
    role = forms.ChoiceField(
        choices=TeacherRole.choices, initial=TeacherRole.TITULAR, required=True, label="Rol"
    )
    start_date = forms.DateField(required=False, label="Inicio", help_text="Por defecto: hoy")
    end_date = forms.DateField(required=False, label="Fin", help_text="Opcional")


# ======================================================
# Academic Period
# ======================================================
@admin.register(AcademicPeriod)
class AcademicPeriodAdmin(admin.ModelAdmin):
    list_display = ("name", "start_date", "end_date", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)
    ordering = ("-start_date",)
    readonly_fields = ("created_at", "updated_at")
    actions = ("set_as_only_active", "export_csv", "rollover_from_selected")
    action_form = RolloverActionForm

    @admin.action(description="Marcar seleccionado(s) como período activo (único)")
    def set_as_only_active(self, request, queryset):
        updated = 0
        for period in queryset:
            acad_cmd.activate_period(period) 
            updated += 1
        messages.success(request, f"{updated} período(s) activado(s) de forma exclusiva.")

    @admin.action(description="Exportar CSV de períodos")
    def export_csv(self, request, queryset):
        headers = ["ID", "Nombre", "Inicio", "Fin", "Activo", "Creado", "Actualizado"]
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(headers)
        for p in queryset:
            w.writerow(
                [
                    p.id,
                    p.name,
                    p.start_date,
                    p.end_date,
                    p.is_active,
                    p.created_at,
                    p.updated_at,
                ]
            )
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = "attachment; filename=periodos.csv"
        return resp

    @admin.action(description="Rollover → crear nuevo período y copiar estructura")
    def rollover_from_selected(self, request, queryset):
        form = RolloverActionForm(request.POST or None)
        if not form.is_valid():
            messages.error(request, "Complete los parámetros del formulario de Rollover (arriba).")
            return
        data = form.cleaned_data
        count = 0
        for src in queryset:
            dest = acad_cmd.rollover_period(
                source_period=src,
                to_name=data["to_name"],
                to_start_date=data["to_start_date"],
                to_end_date=data["to_end_date"],
                copy_courses=data["copy_courses"],
                copy_course_subjects=data["copy_course_subjects"],
                carry_teachers=data["carry_teachers"],
            )
            count += 1
            messages.success(request, f"Rollover de {src} → {dest} exitoso.")
        messages.info(request, f"Rollover realizado para {count} período(s).")


# ======================================================
# Course
# ======================================================
@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = (
        "label",
        "period",
        "grade",
        "section",
        "capacity",
        "homeroom_teacher",
        "is_active",
    )
    list_filter = ("period", "grade", "is_active")
    search_fields = (
        "alias",
        "section",
        "homeroom_teacher__username",
        "homeroom_teacher__first_name",
        "homeroom_teacher__last_name",
    )
    autocomplete_fields = ("homeroom_teacher",)
    ordering = ("period", "grade", "section")
    readonly_fields = ("created_at", "updated_at")
    inlines = (CourseSubjectInline,)
    actions = ("export_csv",)

    @admin.action(description="Exportar CSV de cursos")
    def export_csv(self, request, queryset):
        headers = [
            "ID",
            "Periodo",
            "Nivel",
            "Seccion",
            "Alias",
            "Cupos",
            "ProfesorJefe",
            "Activo",
        ]
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(headers)
        for c in queryset.select_related("period", "homeroom_teacher"):
            w.writerow(
                [
                    c.id,
                    c.period.name,
                    c.get_grade_display(),
                    c.section,
                    c.alias,
                    c.capacity,
                    (c.homeroom_teacher.get_full_name() if c.homeroom_teacher else ""),
                    c.is_active,
                ]
            )
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = "attachment; filename=cursos.csv"
        return resp


# ======================================================
# Subject
# ======================================================
@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "short_name", "area", "active")
    list_filter = ("area", "active")
    search_fields = ("code", "name", "short_name")
    ordering = ("name",)
    readonly_fields = ("created_at", "updated_at")


# ======================================================
# CourseSubject
# ======================================================
@admin.register(CourseSubject)
class CourseSubjectAdmin(admin.ModelAdmin):
    list_display = ("course", "subject", "teacher_badge", "weekly_hours", "is_elective", "active")
    list_filter = ("course__period", "course__grade", "subject__area", "is_elective", "active")
    search_fields = (
        "course__section",
        "subject__name",
        "subject__code",
        "teacher__first_name",
        "teacher__last_name",
        "teacher__username",
    )
    autocomplete_fields = ("course", "subject", "teacher")
    ordering = ("course__period__start_date", "course__grade", "course__section", "subject__name")
    readonly_fields = ("created_at", "updated_at")
    inlines = (TeacherAssignmentInline,)
    actions = ("assign_teacher_bulk", "export_csv")
    action_form = AssignTeacherActionForm 

    @admin.display(description="Docente responsable")
    def teacher_badge(self, obj):
        if obj.teacher:
            color = "#1b5e20" if obj.teacher.is_active else "#9e9e9e"
            return format_html(
                '<span style="padding:2px 6px;border-radius:4px;background:{};color:#fff;">{}</span>',
                color,
                obj.teacher.get_full_name() or obj.teacher.username,
            )
        return format_html('<span style="padding:2px 6px;border-radius:4px;background:#b71c1c;color:#fff;">Sin docente</span>')

    @admin.action(description="Asignar docente (a asignaturas seleccionadas)")
    def assign_teacher_bulk(self, request, queryset):
        form = AssignTeacherActionForm(request.POST or None)
        if not form.is_valid():
            messages.error(request, "Debe indicar docente y parámetros del formulario (arriba).")
            return
        data = form.cleaned_data
        teacher_id = data["teacher_id"]
        role = data["role"]
        start = data.get("start_date") or localdate()
        end = data.get("end_date")
        affected = 0
        for cs in queryset.select_related("course", "subject"):
            acad_cmd.assign_teacher(
                course_subject=cs,
                teacher_id=teacher_id,
                role=role,
                start_date=start,
                end_date=end,
                replace_responsible=True,
            )
            affected += 1
        messages.success(request, f"Docente asignado en {affected} curso-asignatura(s).")

    @admin.action(description="Exportar CSV de asignaturas por curso")
    def export_csv(self, request, queryset):
        headers = [
            "ID",
            "Periodo",
            "Curso",
            "Asignatura",
            "Docente",
            "Horas",
            "Optativa",
            "Activo",
        ]
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(headers)
        for cs in queryset.select_related("course", "course__period", "subject", "teacher"):
            w.writerow(
                [
                    cs.id,
                    cs.course.period.name,
                    cs.course.label,
                    cs.subject.name,
                    (cs.teacher.get_full_name() if cs.teacher else ""),
                    cs.weekly_hours,
                    cs.is_elective,
                    cs.active,
                ]
            )
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = "attachment; filename=curso_asignaturas.csv"
        return resp


# ======================================================
# TeacherAssignment
# ======================================================
@admin.register(TeacherAssignment)
class TeacherAssignmentAdmin(admin.ModelAdmin):
    list_display = ("course_subject", "teacher", "role", "start_date", "end_date", "is_active")
    list_filter = ("role", "start_date", "end_date", "course_subject__course__period")
    search_fields = (
        "teacher__username",
        "teacher__first_name",
        "teacher__last_name",
        "course_subject__subject__name",
    )
    autocomplete_fields = ("teacher", "course_subject")
    ordering = ("-start_date",)
    readonly_fields = ("created_at", "updated_at")


# ======================================================
# AcademicCalendarEvent
# ======================================================
@admin.register(AcademicCalendarEvent)
class AcademicCalendarEventAdmin(admin.ModelAdmin):
    list_display = ("title", "period", "event_type", "start", "end", "location")
    list_filter = ("period", "event_type", "start")
    search_fields = ("title", "location")
    ordering = ("-start",)
    readonly_fields = ("created_at", "updated_at")
    actions = ("export_csv",)

    @admin.action(description="Exportar CSV de eventos")
    def export_csv(self, request, queryset):
        headers = ["ID", "Período", "Título", "Tipo", "Inicio", "Fin", "Lugar"]
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(headers)
        for e in queryset.select_related("period"):
            w.writerow([e.id, e.period.name, e.title, e.event_type, e.start, e.end, e.location])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = "attachment; filename=eventos.csv"
        return resp


# ======================================================
# Student
# ======================================================
@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("full_name", "rut", "is_active", "risk_level")
    list_filter = ("is_active", "risk_level")
    search_fields = ("first_name", "last_name", "rut")
    ordering = ("last_name", "first_name")
    autocomplete_fields = ("guardians",)
    readonly_fields = ("created_at", "updated_at")
    if HAS_MATRICULAS:
        inlines = (EnrollmentInline,)
