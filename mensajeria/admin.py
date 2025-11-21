from __future__ import annotations

import csv
from io import StringIO

from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils.html import format_html
from django.utils.timezone import localtime

from .models.domain import (
    Contact,
    MessageTemplate,
    BroadcastCampaign,
    OutboxMessage,
)

from .models.domain import DeliveryLog
from .tasks.process import worker_run_once


# =========================
# Contactos
# =========================
@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ("id", "name_short", "email", "phone", "active_badge", "created_at")
    search_fields = ("name", "first_name", "last_name", "email", "phone", "source")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Nombre", ordering="name")
    def name_short(self, obj):
        return obj.name or f"{getattr(obj, 'first_name', '')} {getattr(obj, 'last_name', '')}".strip()

    @admin.display(description="Activo")
    def active_badge(self, obj):
        active = getattr(obj, "active", True)
        color = "#28a745" if active else "#dc3545"
        label = "Sí" if active else "No"
        return format_html('<span style="padding:2px 6px;border-radius:4px;background:{};color:#fff;">{}</span>', color, label)

    @admin.action(description="Exportar CSV")
    def export_csv(self, request, queryset):
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "name", "email", "phone", "active", "tags", "source", "created_at"])
        for c in queryset.iterator():
            tags = ",".join((c.tags or [])) if hasattr(c, "tags") and isinstance(c.tags, list) else ""
            w.writerow([
                c.id,
                c.name or f"{getattr(c, 'first_name', '')} {getattr(c, 'last_name', '')}".strip(),
                getattr(c, "email", "") or "",
                getattr(c, "phone", "") or "",
                "1" if getattr(c, "active", True) else "0",
                tags,
                getattr(c, "source", "") or "",
                localtime(getattr(c, "created_at")).isoformat() if getattr(c, "created_at", None) else "",
            ])
        resp = HttpResponse("\ufeff" + buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="contacts_admin.csv"'
        return resp

    actions = ["export_csv"]


# =========================
# Plantillas
# =========================
@admin.register(MessageTemplate)
class MessageTemplateAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "name", "channel", "active_badge", "locale", "created_at")
    list_filter = ("channel", "locale", "created_at")
    search_fields = ("code", "name", "subject", "body")
    ordering = ("code",)
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Activo")
    def active_badge(self, obj):
        active = getattr(obj, "is_active", True)
        color = "#28a745" if active else "#dc3545"
        label = "Sí" if active else "No"
        return format_html('<span style="padding:2px 6px;border-radius:4px;background:{};color:#fff;">{}</span>', color, label)


# =========================
# Outbox inline - para campañas
# =========================
class OutboxInline(admin.TabularInline):
    model = OutboxMessage
    extra = 0
    fields = ("channel", "subject", "to_email", "to_phone", "status", "scheduled_at", "created_at")
    readonly_fields = ("created_at",)
    show_change_link = True


# =========================
# Campañas
# =========================
@admin.register(BroadcastCampaign)
class BroadcastCampaignAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "template", "channel", "status", "recipients", "created_at")
    list_filter = ("channel", "status", "created_at")
    search_fields = ("name", "template__code", "template__name")
    ordering = ("-created_at",)
    inlines = [OutboxInline]
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Destinatarios")
    def recipients(self, obj):
        return getattr(obj, "total_recipients", "") or OutboxMessage.objects.filter(campaign=obj).count()

    @admin.action(description="Enviar (worker una pasada)")
    def accion_enviar_batch(self, request, queryset):
        total = 0
        for _ in queryset:
            total += worker_run_once(batch_size=200)
        self.message_user(request, f"Procesadas {total} entregas (batch).", level=messages.INFO)

    actions = ["accion_enviar_batch"]


# =========================
# Outbox
# =========================
@admin.register(OutboxMessage)
class OutboxMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "campaign", "channel", "subject_short", "destino", "status_badge", "created_at")
    list_filter = ("channel", "status", "created_at")
    search_fields = ("subject", "to_email", "to_phone")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Asunto")
    def subject_short(self, obj):
        return (obj.subject or "")[:60]

    @admin.display(description="Destino")
    def destino(self, obj):
        if getattr(obj, "to_email", None):
            return obj.to_email
        if getattr(obj, "to_phone", None):
            return obj.to_phone
        return "-"

    @admin.display(description="Estado")
    def status_badge(self, obj):
        color = {
            "PENDING": "#6c757d",
            "SCHEDULED": "#0dcaf0",
            "SENT": "#198754",
            "FAILED": "#dc3545",
        }.get(obj.status, "#6c757d")
        return format_html('<b style="background:{};color:#fff;padding:2px 6px;border-radius:4px;">{}</b>', color, obj.status)

    @admin.action(description="Reintentar")
    def accion_retry(self, request, queryset):
        updated = queryset.update(status="PENDING")
        self.message_user(request, f"Reintentos programados: {updated}", level=messages.SUCCESS)

    @admin.action(description="Exportar CSV")
    def accion_exportar_csv(self, request, queryset):
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "campaign_id", "channel", "subject", "to_email", "to_phone", "status", "scheduled_at", "created_at"])
        for m in queryset.iterator():
            w.writerow([
                m.id,
                getattr(m, "campaign_id", None),
                m.channel,
                (m.subject or "")[:140],
                getattr(m, "to_email", "") or "",
                getattr(m, "to_phone", "") or "",
                m.status,
                localtime(getattr(m, "scheduled_at")).isoformat() if getattr(m, "scheduled_at", None) else "",
                localtime(getattr(m, "created_at")).isoformat() if getattr(m, "created_at", None) else "",
            ])
        resp = HttpResponse("\ufeff" + buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="outbox_admin.csv"'
        return resp

    actions = ["accion_retry", "accion_exportar_csv"]


# =========================
# DeliveryLog (si existe)
# =========================
if DeliveryLog:

    @admin.register(DeliveryLog) 
    class DeliveryLogAdmin(admin.ModelAdmin):
        list_display = ("id", "message", "provider", "provider_message", "status", "created_at")
        list_filter = ("provider", "status", "created_at")
        search_fields = ("provider", "message")
        ordering = ("-created_at",)
        readonly_fields = ("created_at", "updated_at")

        @admin.display(description="Mensaje Proveedor")
        def provider_message(self, obj):
            return getattr(obj, "provider_message_id", "-") or "-"
