from __future__ import annotations

import csv
from io import StringIO

from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import format_html

from .models.domain import (
    FeatureFlag,
    SystemSetting,
    BannerMessage,
    MaintenanceWindow,
    ApiToken,
    CoreLock,
)

# ---------------------------
# Feature Flags
# ---------------------------
@admin.register(FeatureFlag)
class FeatureFlagAdmin(admin.ModelAdmin):
    list_display = ("slug", "environment", "is_enabled", "rollout_percentage", "active_now", "updated_at")
    list_filter = ("environment", "is_enabled")
    search_fields = ("slug", "name", "description")
    ordering = ("slug",)
    readonly_fields = ("created_at", "updated_at")

    actions = ["action_enable", "action_disable", "action_export_csv"]

    @admin.display(boolean=True, description="Vigente ahora")
    def active_now(self, obj: FeatureFlag):
        return obj.is_active_now()

    @admin.action(description="Habilitar seleccionados")
    def action_enable(self, request, queryset):
        n = queryset.update(is_enabled=True)
        self.message_user(request, f"Se habilitaron {n} feature flags.", level=messages.SUCCESS)

    @admin.action(description="Deshabilitar seleccionados")
    def action_disable(self, request, queryset):
        n = queryset.update(is_enabled=False)
        self.message_user(request, f"Se deshabilitaron {n} feature flags.", level=messages.WARNING)

    @admin.action(description="Exportar CSV (básico)")
    def action_export_csv(self, request, queryset):
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(["slug", "name", "environment", "enabled", "rollout", "starts_at", "ends_at"])
        for f in queryset:
            w.writerow([f.slug, f.name, f.environment, f.is_enabled, f.rollout_percentage, f.starts_at, f.ends_at])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="feature_flags.csv"'
        return resp


# ---------------------------
# System Settings
# ---------------------------
@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    list_display = ("key", "type", "is_secret_badge", "updated_at")
    list_filter = ("type", "is_secret")
    search_fields = ("key", "description")
    ordering = ("key",)
    readonly_fields = ("created_at", "updated_at")

    actions = ["action_soft_delete"]

    @admin.display(description="Secreta")
    def is_secret_badge(self, obj: SystemSetting):
        label = "Sí" if obj.is_secret else "No"
        color = "#d9534f" if obj.is_secret else "#5cb85c"
        return format_html('<span style="padding:2px 6px;border-radius:4px;background:{};color:#fff;">{}</span>', color, label)

    @admin.action(description="Eliminar (soft delete)")
    def action_soft_delete(self, request, queryset):
        n = 0
        for s in queryset:
            if not s.is_deleted:
                s.delete()
                n += 1
        if n:
            self.message_user(request, f"{n} setting(s) marcados como eliminados.", level=messages.INFO)


# ---------------------------
# Banners
# ---------------------------
@admin.register(BannerMessage)
class BannerMessageAdmin(admin.ModelAdmin):
    list_display = ("title", "level", "is_dismissible", "starts_at", "ends_at", "active_now")
    list_filter = ("level", "is_dismissible")
    search_fields = ("title", "message")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")

    @admin.display(boolean=True, description="Vigente ahora")
    def active_now(self, obj: BannerMessage):
        return obj.is_active_now()


# ---------------------------
# Maintenance
# ---------------------------
@admin.register(MaintenanceWindow)
class MaintenanceWindowAdmin(admin.ModelAdmin):
    list_display = ("scope", "starts_at", "ends_at", "is_active")
    list_filter = ("scope",)
    search_fields = ("reason",)
    ordering = ("-starts_at",)
    readonly_fields = ("created_at", "updated_at")

    @admin.display(boolean=True, description="Activa")
    def is_active(self, obj: MaintenanceWindow):
        return obj.is_active_now()


# ---------------------------
# API Tokens
# ---------------------------
@admin.register(ApiToken)
class ApiTokenAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "scope", "last4", "is_active", "expires_at", "last_used_at")
    list_filter = ("scope", "is_active")
    search_fields = ("name", "scope", "last4")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at", "last_used_at")

    actions = ["action_deactivate_expired"]

    @admin.action(description="Desactivar tokens expirados")
    def action_deactivate_expired(self, request, queryset):
        now = timezone.now()
        n = queryset.filter(is_active=True, expires_at__isnull=False, expires_at__lt=now).update(is_active=False)
        if n:
            self.message_user(request, f"Desactivados {n} token(s) expirados.", level=messages.WARNING)
        else:
            self.message_user(request, "No había tokens expirados activos.", level=messages.INFO)


# ---------------------------
# Locks
# ---------------------------
@admin.register(CoreLock)
class CoreLockAdmin(admin.ModelAdmin):
    list_display = ("name", "acquired_by", "acquired_at", "ttl_seconds", "stale")
    search_fields = ("name", "acquired_by")
    ordering = ("-acquired_at",)

    @admin.display(boolean=True, description="Obsoleto")
    def stale(self, obj: CoreLock):
        return obj.acquired_at <= timezone.now() - timezone.timedelta(seconds=obj.ttl_seconds)
