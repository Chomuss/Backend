from __future__ import annotations

from django.contrib import admin
from django.utils import timezone

from .models.domain import (
    AppClient,
    Device,
    UserPreference,
    Shortcut,
    FeedItem,
    FeedRead,
)


# =========================
# AppClient
# =========================
@admin.register(AppClient)
class AppClientAdmin(admin.ModelAdmin):
    list_display = ("id", "platform", "package_id", "min_supported_version", "updated_at")
    list_filter = ("platform",)
    search_fields = ("package_id",)
    readonly_fields = ("created_at", "updated_at")


# =========================
# Device
# =========================
@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "platform",
        "device_uid",
        "name",
        "brand",
        "model",
        "app_version",
        "status",
        "last_ip",
        "last_seen",
        "is_deleted",
    )
    list_filter = ("platform", "status", "is_deleted")
    search_fields = ("device_uid", "name", "brand", "model", "app_version", "user__username", "last_ip")
    readonly_fields = ("created_at", "updated_at", "last_seen")
    actions = ("action_soft_delete", "action_hard_delete", "action_block", "action_unblock", "action_retire")

    def action_soft_delete(self, request, queryset):
        now = timezone.now()
        updated = queryset.filter(is_deleted=False).update(is_deleted=True, deleted_at=now)
        self.message_user(request, f"Soft delete aplicado a {updated} dispositivos.")
    action_soft_delete.short_description = "Soft delete dispositivos seleccionados"

    def action_hard_delete(self, request, queryset):
        count = queryset.count()
        queryset.delete()
        self.message_user(request, f"Hard delete de {count} dispositivos.")
    action_hard_delete.short_description = "Hard delete dispositivos seleccionados"

    def action_block(self, request, queryset):
        updated = queryset.update(status="BLOCKED")
        self.message_user(request, f"{updated} dispositivos bloqueados.")
    action_block.short_description = "Bloquear dispositivos seleccionados"

    def action_unblock(self, request, queryset):
        updated = queryset.update(status="ACTIVE")
        self.message_user(request, f"{updated} dispositivos activados.")
    action_unblock.short_description = "Activar dispositivos seleccionados"

    def action_retire(self, request, queryset):
        updated = queryset.update(status="RETIRED")
        self.message_user(request, f"{updated} dispositivos retirados.")
    action_retire.short_description = "Retirar dispositivos seleccionados"


# =========================
# UserPreference
# =========================
@admin.register(UserPreference)
class UserPreferenceAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "scope", "key", "value", "updated_at")
    list_filter = ("scope",)
    search_fields = ("key", "value", "user__username")
    readonly_fields = ("created_at", "updated_at")


# =========================
# Shortcut
# =========================
@admin.register(Shortcut)
class ShortcutAdmin(admin.ModelAdmin):
    list_display = ("id", "user_display", "url", "created_at")
    list_filter = ("created_at",)
    search_fields = ("url", "user__username")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Usuario")
    def user_display(self, obj):
        return getattr(obj.user, "username", "-")

# =========================
# FeedItem
# =========================
@admin.register(FeedItem)
class FeedItemAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "starts_at", "created_at")
    list_filter = ("starts_at", "created_at")
    search_fields = ("title", "body")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Título")
    def title_display(self, obj):
        return (obj.title or "")[:80]


# =========================
# FeedRead
# =========================
@admin.register(FeedRead)
class FeedReadAdmin(admin.ModelAdmin):
    list_display = ("id", "user_display", "feed_item_display", "pinned", "read_at", "dismissed_at", "updated_at")
    list_filter = ("pinned", "read_at", "dismissed_at")
    search_fields = ("user__username", "feed_item__title")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Usuario")
    def user_display(self, obj):
        return getattr(obj.user, "username", "-")

    @admin.display(description="Noticia")
    def feed_item_display(self, obj):
        return getattr(obj.feed_item, "title", "-")
