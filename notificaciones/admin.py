from __future__ import annotations

from django.contrib import admin
from django.utils.html import format_html

from .models.domain import (
    NotificationTemplate,
    NotificationTopic,
    Subscription,
    ChannelEndpoint,
    Notification,
    NotificationAttachment,
    DeliveryAttempt,
)


# =========================
# Templates
# =========================
@admin.register(NotificationTemplate)
class NotificationTemplateAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "name", "channel", "locale", "version", "is_active", "created_at")
    list_filter = ("channel", "locale", "is_active", "created_at")
    search_fields = ("code", "name", "body")
    ordering = ("code", "locale", "-version")
    readonly_fields = ("created_at", "updated_at")


# =========================
# Topics
# =========================
@admin.register(NotificationTopic)
class NotificationTopicAdmin(admin.ModelAdmin):
    list_display = ("id", "slug", "name", "default_channel", "is_active", "created_at")
    list_filter = ("default_channel", "is_active", "created_at")
    search_fields = ("slug", "name")
    ordering = ("slug",)
    readonly_fields = ("created_at", "updated_at")


# =========================
# Subscriptions
# =========================
@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "recipient", "channel", "topic", "allowed", "changed_at")
    list_filter = ("channel", "allowed", "topic", "changed_at")
    search_fields = ("recipient", "user__username")
    ordering = ("-changed_at", "-id")
    readonly_fields = ("created_at", "updated_at")


# =========================
# Notification inlines
# =========================
class AttachmentInline(admin.TabularInline):
    model = NotificationAttachment
    extra = 0
    fields = ("title", "file", "mime", "size", "created_at")
    readonly_fields = ("created_at",)
    show_change_link = True


class AttemptInline(admin.TabularInline):
    model = DeliveryAttempt
    extra = 0
    fields = ("provider", "status", "response_code", "tried_at", "duration_ms")
    readonly_fields = ("tried_at",)
    show_change_link = True


# =========================
# Notifications
# =========================
@admin.action(description="Cancelar notificaciones seleccionadas")
def cancel_selected(modeladmin, request, queryset):
    updated = queryset.exclude(status="CANCELLED").update(status="CANCELLED")
    modeladmin.message_user(request, f"Canceladas {updated} notificaciones.")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "channel",
        "recipient",
        "subject_short",
        "priority",
        "status_badge",
        "scheduled_at",
        "sent_at",
        "created_at",
    )
    list_filter = ("channel", "priority", "status", "scheduled_at", "sent_at", "created_at")
    search_fields = ("recipient", "subject", "body", "recipient_display")
    ordering = ("-created_at", "-id")
    inlines = [AttachmentInline, AttemptInline]
    actions = [cancel_selected]
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Asunto")
    def subject_short(self, obj):
        s = (obj.subject or "").strip() or (obj.body or "")[:60]
        return (s[:57] + "...") if len(s) > 60 else s

    @admin.display(description="Estado")
    def status_badge(self, obj):
        color_map = {
            "QUEUED": "#777",
            "PROCESSING": "#31708f",
            "SENT": "#5cb85c",
            "FAILED": "#d9534f",
            "RETRY": "#f0ad4e",
            "CANCELLED": "#999",
        }
        color = color_map.get(obj.status, "#777")
        return format_html(
            '<span style="padding:2px 6px;border-radius:4px;background:{};color:#fff;">{}</span>',
            color,
            obj.status,
        )


# =========================
# Channel endpoints
# =========================
@admin.register(ChannelEndpoint)
class ChannelEndpointAdmin(admin.ModelAdmin):
    list_display = ("id", "channel", "provider", "name", "is_default", "is_active")
    list_filter = ("channel", "provider", "is_default", "is_active")
    search_fields = ("name", "provider")
    ordering = ("channel", "name")
    readonly_fields = ("created_at", "updated_at")


# =========================
# Attempts (detalle)
# =========================
@admin.register(DeliveryAttempt)
class DeliveryAttemptAdmin(admin.ModelAdmin):
    list_display = ("id", "notification", "provider", "status", "response_code", "tried_at", "duration_ms")
    list_filter = ("provider", "status", "tried_at")
    search_fields = ("response_code", "provider_message_id", "error_category")
    ordering = ("-tried_at", "-id")
    readonly_fields = ("created_at", "updated_at")
