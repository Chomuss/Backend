from __future__ import annotations

import csv
from io import StringIO

from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils.html import format_html
from django.utils.timezone import localtime

from .models.domain import BlockDefinition, Room, TimetableEntry, TimetableException


# =========================
# Bloques
# =========================
@admin.register(BlockDefinition)
class BlockDefinitionAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "start_time", "end_time", "minutes")
    list_filter = ("start_time", "end_time")
    search_fields = ("code",)
    ordering = ("start_time", "code")
    readonly_fields = ("created_at", "updated_at")


# =========================
# Salas
# =========================
@admin.action(description="Activar salas seleccionadas")
def activar_salas(modeladmin, request, queryset):
    n = queryset.update(is_active=True)
    modeladmin.message_user(request, f"{n} sala(s) activada(s).", level=messages.SUCCESS)


@admin.action(description="Desactivar salas seleccionadas")
def desactivar_salas(modeladmin, request, queryset):
    n = queryset.update(is_active=False)
    modeladmin.message_user(request, f"{n} sala(s) desactivada(s).", level=messages.WARNING)


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "name", "capacity", "active_badge", "created_at")
    list_filter = ("is_active", "capacity", "created_at")
    search_fields = ("code", "name")
    ordering = ("code",)
    actions = [activar_salas, desactivar_salas]
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Activa")
    def active_badge(self, obj):
        color = "#28a745" if obj.is_active else "#dc3545"
        label = "Sí" if obj.is_active else "No"
        return format_html(
            '<b style="background:{};color:#fff;padding:2px 6px;border-radius:4px;">{}</b>',
            color,
            label,
        )


# =========================
# Entradas de horario
# =========================
@admin.action(description="Exportar CSV (entradas)")
def export_entries_csv(modeladmin, request, queryset):
    headers = [
        "id", "period", "day_of_week",
        "block_id", "block_start", "block_end",
        "course_subject", "teacher", "room_id", "room_code",
        "notes", "created_at",
    ]
    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for e in queryset.select_related("block", "room"):
        w.writerow([
            e.id, e.period_id, e.day_of_week,
            e.block_id, str(e.block.start_time), str(e.block.end_time),
            e.course_subject_id, e.teacher_id,
            e.room_id, (e.room.code if e.room_id else ""),
            e.notes,
            localtime(e.created_at).isoformat() if e.created_at else "",
        ])
    out = "\ufeff" + buf.getvalue()
    resp = HttpResponse(out, content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = "attachment; filename=horario_entries.csv"
    return resp


@admin.register(TimetableEntry)
class TimetableEntryAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "period",
        "day_of_week",
        "block",
        "room",
        "teacher",
        "course_subject",
        "notes_short",
        "created_at",
    )
    list_filter = (
        "period",
        "day_of_week",
        "block",
        "room",
        "teacher",
        "course_subject",
        "created_at",
    )
    search_fields = ("notes",)
    ordering = ("period", "day_of_week", "block__start_time")
    actions = [export_entries_csv]
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Notas")
    def notes_short(self, obj):
        if not obj.notes:
            return "—"
        txt = str(obj.notes)
        return txt if len(txt) <= 32 else f"{txt[:29]}…"


# =========================
# Excepciones
# =========================
@admin.action(description="Exportar CSV (excepciones)")
def export_exceptions_csv(modeladmin, request, queryset):
    headers = ["id", "timetable_id", "date", "action", "new_room", "new_teacher", "notes", "created_at"]
    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for x in queryset.select_related("timetable", "timetable__room", "timetable__block"):
        w.writerow([
            x.id,
            x.timetable_id,
            x.date.isoformat() if x.date else "",
            x.action,
            x.new_room_id or "",
            x.new_teacher_id or "",
            x.notes,
            localtime(x.created_at).isoformat() if x.created_at else "",
        ])
    out = "\ufeff" + buf.getvalue()
    resp = HttpResponse(out, content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = "attachment; filename=horario_excepciones.csv"
    return resp


@admin.register(TimetableException)
class TimetableExceptionAdmin(admin.ModelAdmin):
    list_display = ("id", "timetable", "date", "action", "new_room", "new_teacher", "notes_short", "created_at")
    list_filter = ("action", "date", "created_at")
    search_fields = ("notes",)
    ordering = ("-date", "-id")
    actions = [export_exceptions_csv]
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Notas")
    def notes_short(self, obj):
        if not obj.notes:
            return "—"
        txt = str(obj.notes)
        return txt if len(txt) <= 32 else f"{txt[:29]}…"
