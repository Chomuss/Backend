from __future__ import annotations

import csv
from io import StringIO

from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils.html import format_html
from django.utils.timezone import localtime, now

from .models.domain import (
    Action,
    FollowUp,
    Observation,
    ObservationAttachment,
    ObservationTag,
    Referral,
)

# ======================================================
# Catálogo de etiquetas
# ======================================================
@admin.register(ObservationTag)
class ObservationTagAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "slug", "active", "created_at")
    list_filter = ("active",)
    search_fields = ("name", "slug")
    ordering = ("name",)
    readonly_fields = ("created_at", "updated_at")


# ======================================================
# Inlines
# ======================================================
class AttachmentInline(admin.TabularInline):
    model = ObservationAttachment
    extra = 0
    fields = ("title", "file", "content_type", "size", "uploaded_by", "created_at")
    readonly_fields = ("content_type", "size", "uploaded_by", "created_at")
    can_delete = True
    show_change_link = True


class FollowUpInline(admin.TabularInline):
    model = FollowUp
    extra = 0
    fields = ("title", "due_at", "status", "responsible", "completed_at", "created_at")
    readonly_fields = ("created_at", "completed_at")
    show_change_link = True


class ActionInline(admin.TabularInline):
    model = Action
    extra = 0
    fields = ("type", "description", "responsible", "due_at", "compliance", "fulfilled_at", "created_at")
    readonly_fields = ("created_at", "fulfilled_at")
    show_change_link = True


class ReferralInline(admin.TabularInline):
    model = Referral
    extra = 0
    fields = ("type", "notes", "target_ct", "target_id", "created_at")
    readonly_fields = ("created_at",)
    show_change_link = True



# ======================================================
# Acciones masivas
# ======================================================
@admin.action(description="Cerrar observaciones seleccionadas")
def close_selected(modeladmin, request, queryset):
    updated = queryset.exclude(status="CERRADA").update(status="CERRADA")
    if updated:
        modeladmin.message_user(request, f"Se cerraron {updated} observación(es).", level=messages.SUCCESS)
    else:
        modeladmin.message_user(request, "No había observaciones para cerrar.", level=messages.INFO)


@admin.action(description="Reabrir observaciones seleccionadas (→ EN_GESTION)")
def reopen_selected(modeladmin, request, queryset):
    updated = queryset.filter(status="CERRADA").update(status="EN_GESTION")
    if updated:
        modeladmin.message_user(request, f"Se reabrieron {updated} observación(es).", level=messages.SUCCESS)
    else:
        modeladmin.message_user(request, "No había observaciones cerradas para reabrir.", level=messages.INFO)


@admin.action(description="Marcar como compartidas con apoderados (administrativo)")
def mark_shared(modeladmin, request, queryset):
    updated = queryset.update(shared_with_guardians=True, last_shared_at=now())
    if updated:
        modeladmin.message_user(
            request,
            f"Se marcaron {updated} observación(es) como 'compartidas' (sin validar consentimiento).",
            level=messages.WARNING,
        )
    else:
        modeladmin.message_user(request, "No se actualizó ninguna observación.", level=messages.INFO)


@admin.action(description="Exportar CSV (seguro: sin texto sensible)")
def export_csv_safe(modeladmin, request, queryset):
    """
    Exportación ligera sin campos sensibles (omite 'summary' y 'details').
    Incluye IDs para cruce externo.
    """
    headers = [
        "id",
        "student_id",
        "student",
        "course_id",
        "course",
        "author",
        "type",
        "severity",
        "status",
        "title",
        "occurred_at",
        "sensitive",
        "visibility_scope",
        "shared_with_guardians",
        "last_shared_at",
        "created_at",
    ]
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)

    for obj in queryset.select_related("student", "course", "author"):
        row = [
            obj.id,
            getattr(obj.student, "id", None),
            str(obj.student),
            getattr(obj.course, "id", None),
            str(obj.course) if obj.course_id else "",
            getattr(obj.author, "username", "") if obj.author_id else "",
            obj.type,    
            obj.severity, 
            obj.status,    
            obj.title,
            localtime(obj.occurred_at).isoformat() if obj.occurred_at else "",
            "Sí" if obj.sensitive else "No",
            obj.visibility_scope, 
            "Sí" if obj.shared_with_guardians else "No",
            localtime(obj.last_shared_at).isoformat() if obj.last_shared_at else "",
            localtime(obj.created_at).isoformat() if obj.created_at else "",
        ]
        writer.writerow(row)

    resp = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = "attachment; filename=observaciones.csv"
    return resp


# ======================================================
# Admin principal
# ======================================================
@admin.register(Observation)
class ObservationAdmin(admin.ModelAdmin):
    # Listado
    list_display = (
        "id",
        "student_short",
        "course_short",
        "title",
        "type",
        "severity",
        "status",
        "sensitive_badge",
        "scope_badge",
        "occurred_at",
        "created_at",
    )
    list_filter = (
        "type",
        "severity",
        "status",
        "sensitive",
        "visibility_scope",
        "created_at",
        "occurred_at",
        "shared_with_guardians",
        "tags",
    )
    search_fields = (
        "title",
        "summary",
        "author__username",
        "student__first_name",
        "student__last_name",
    )
    date_hierarchy = "occurred_at"
    ordering = ("-occurred_at", "-id")

    # Edición
    readonly_fields = ("created_at", "updated_at", "last_shared_at")
    filter_horizontal = ("tags", "watchers")
    fieldsets = (
        ("Alumno y curso", {"fields": ("student", "period", "course")}),
        ("Autores y colaboradores", {"fields": ("author", "coauthor", "assigned_to", "watchers")}),
        ("Clasificación", {"fields": ("type", "severity", "status")}),
        ("Contenido", {"fields": ("title", "summary", "occurred_at", "details", "referred_to")}),
        (
            "Privacidad y compartición",
            {
                "fields": (
                    "sensitive",
                    "visibility_scope",
                    "consent_status",
                    "consent_record",
                    "shared_with_guardians",
                    "last_shared_at",
                )
            },
        ),
        ("Etiquetas", {"fields": ("tags",)}),
        ("Metadatos", {"classes": ("collapse",), "fields": ("created_at", "updated_at")}),
    )

    inlines = [FollowUpInline, ActionInline, AttachmentInline, ReferralInline]
    actions = [close_selected, reopen_selected, mark_shared, export_csv_safe]

    # --------- Queryset optimizado ----------
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related("student", "period", "course", "author", "coauthor", "assigned_to").prefetch_related(
            "tags", "watchers"
        )

    # --------- helpers visuales ----------
    @admin.display(description="Alumno", ordering="student")
    def student_short(self, obj):
        return str(obj.student)

    @admin.display(description="Curso", ordering="course")
    def course_short(self, obj):
        return str(obj.course) if obj.course_id else "-"

    @admin.display(description="Sensible")
    def sensitive_badge(self, obj):
        color = "#d9534f" if obj.sensitive else "#5cb85c"
        label = "Sí" if obj.sensitive else "No"
        return format_html(
            '<span style="padding:2px 6px;border-radius:4px;background:{};color:#fff;">{}</span>',
            color,
            label,
        )

    @admin.display(description="Visibilidad")
    def scope_badge(self, obj):
        return format_html(
            '<span style="padding:2px 6px;border-radius:4px;background:#428bca;color:#fff;">{}</span>',
            obj.visibility_scope,
        )

    # --------- bloqueo en cerradas ----------
    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj and obj.status == "CERRADA":
            ro.extend(
                [
                    "student",
                    "period",
                    "course",
                    "author",
                    "coauthor",
                    "assigned_to",
                    "title",
                    "summary",
                    "occurred_at",
                    "details",
                    "type",
                    "severity",
                    "visibility_scope",
                    "consent_status",
                    "consent_record",
                    "shared_with_guardians",
                    "tags",
                    "watchers",
                ]
            )
        return ro


# ======================================================
# Admins secundarios
# ======================================================
@admin.register(ObservationAttachment)
class ObservationAttachmentAdmin(admin.ModelAdmin):
    list_display = ("id", "observation", "title", "content_type", "size", "uploaded_by", "created_at")
    search_fields = ("title", "file", "uploaded_by__username")
    list_filter = ("content_type", "created_at")
    ordering = ("-created_at",)
    readonly_fields = ("content_type", "size", "uploaded_by", "created_at", "updated_at")


@admin.register(FollowUp)
class FollowUpAdmin(admin.ModelAdmin):
    list_display = ("id", "observation", "title", "due_at", "status", "responsible", "completed_at", "created_at")
    list_filter = ("status", "due_at", "created_at")
    search_fields = ("title", "notes", "responsible__username")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at", "completed_at")


@admin.register(Action)
class ActionAdmin(admin.ModelAdmin):
    list_display = ("id", "observation", "type", "responsible", "due_at", "compliance", "fulfilled_at", "created_at")
    list_filter = ("type", "compliance", "due_at", "created_at")
    search_fields = ("description", "responsible__username")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at", "fulfilled_at")


@admin.register(Referral)
class ReferralAdmin(admin.ModelAdmin):
    list_display = ("id", "observation", "type", "target_ct", "target_id", "created_at")
    list_filter = ("type", "created_at")
    search_fields = ("notes",)
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")

