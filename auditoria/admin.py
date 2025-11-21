from __future__ import annotations

import csv
from io import StringIO

from django.contrib import admin
from django.http import HttpResponse
from django.utils.html import format_html

from .models.domain import AuditEvent, AuditChange, AuditDailyStat


# =========================
# Inlines
# =========================
class AuditChangeInline(admin.TabularInline):
    model = AuditChange
    extra = 0
    fields = ("field", "old_value_short", "new_value_short")
    readonly_fields = ("field", "old_value_short", "new_value_short")

    @admin.display(description="Old")
    def old_value_short(self, obj):
        s = str(obj.old_value)
        return s if len(s) <= 80 else s[:77] + "..."

    @admin.display(description="New")
    def new_value_short(self, obj):
        s = str(obj.new_value)
        return s if len(s) <= 80 else s[:77] + "..."


# =========================
# Admin: AuditEvent
# =========================
@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "occurred_at",
        "app",
        "verb",
        "outcome",
        "severity_badge",
        "actor_username",
        "target_repr",
        "request_id",
    )
    list_filter = (
        "app",
        "verb",
        "outcome",
        "severity",
        ("occurred_at", admin.DateFieldListFilter),
    )
    search_fields = (
        "actor_username", "actor_email",
        "app", "verb", "request_id", "batch_id",
        "object_repr", "tags",
        "ip_address", "user_agent",
    )
    ordering = ("-occurred_at", "-id")
    readonly_fields = ("created_at", "updated_at")
    inlines = [AuditChangeInline]
    actions = ["export_csv_safe"]

    @admin.display(description="Target")
    def target_repr(self, obj):
        if not obj.target_ct_id or not obj.target_id:
            return "-"
        return f"{obj.target_ct.app_label}.{obj.target_ct.model}:{obj.target_id}"

    @admin.display(description="Severity")
    def severity_badge(self, obj):
        color = {
            "CRIT": "#d9534f",
            "ERROR": "#f0ad4e",
            "WARN": "#f0ad4e",
            "INFO": "#5bc0de",
            "DEBUG": "#5cb85c",
        }.get((obj.severity or "INFO")[:5].upper(), "#5bc0de")
        return format_html(
            '<span style="padding:2px 6px;border-radius:4px;background:{};color:#fff;">{}</span>',
            color,
            obj.severity,
        )

    @admin.action(description="Exportar CSV (seguro)")
    def export_csv_safe(self, request, queryset):
        qs = queryset.only(
            "id", "occurred_at", "app", "verb", "outcome", "severity",
            "actor_id", "actor_username", "actor_email",
            "target_ct", "target_id", "related_ct", "related_id",
            "ip_address", "user_agent", "request_id", "batch_id",
            "object_repr", "tags",
        )
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow([
            "id", "occurred_at", "app", "verb", "outcome", "severity",
            "actor_id", "actor_username", "actor_email",
            "target_ct_id", "target_id", "related_ct_id", "related_id",
            "ip_address", "user_agent", "request_id", "batch_id",
            "object_repr", "tags",
        ])
        for ev in qs:
            w.writerow([
                ev.id, ev.occurred_at.isoformat(), ev.app, ev.verb, ev.outcome, ev.severity,
                ev.actor_id, ev.actor_username, ev.actor_email,
                getattr(ev.target_ct, "id", None), ev.target_id,
                getattr(ev.related_ct, "id", None), ev.related_id,
                ev.ip_address, ev.user_agent, ev.request_id, ev.batch_id,
                ev.object_repr, ";".join(ev.tags or []),
            ])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = "attachment; filename=audit_events.csv"
        return resp


# =========================
# Admin: AuditDailyStat
# =========================
@admin.register(AuditDailyStat)
class AuditDailyStatAdmin(admin.ModelAdmin):
    list_display = ("id", "app", "verb", "outcome", "count")
    list_filter = ("app", "verb", "outcome")
    search_fields = ("app", "verb", "outcome")
    ordering = ("-id",)
    readonly_fields = ("app", "verb", "outcome", "count")


# =========================
# Admin: AuditChange
# =========================
@admin.register(AuditChange)
class AuditChangeAdmin(admin.ModelAdmin):
    list_display = ("id", "event_id", "field", "created_at")
    list_filter = ("created_at",)
    search_fields = ("field", "event__app", "event__verb", "event__actor_username", "event__request_id")
    ordering = ("-id",)
    readonly_fields = ("created_at", "updated_at")
