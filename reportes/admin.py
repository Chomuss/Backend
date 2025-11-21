from django.contrib import admin
from .models.domain import ReportDefinition, ReportRun, ReportDelivery, ReportSubscription

@admin.register(ReportDefinition)
class ReportDefinitionAdmin(admin.ModelAdmin):
    list_display = ("id", "slug", "name", "kind", "is_active", "default_format", "schedule_cron", "created_at")
    list_filter = ("kind", "is_active", "default_format")
    search_fields = ("slug", "name", "description")
    readonly_fields = ("created_at", "updated_at")

@admin.register(ReportRun)
class ReportRunAdmin(admin.ModelAdmin):
    list_display = ("id", "report", "status", "rows", "size_bytes", "started_at", "finished_at")
    list_filter = ("status", "report")
    search_fields = ("report__name", "error", "storage_path")
    readonly_fields = ("started_at", "finished_at")

@admin.register(ReportDelivery)
class ReportDeliveryAdmin(admin.ModelAdmin):
    list_display = ("id", "report", "channel", "target", "is_active")
    list_filter = ("channel", "is_active")
    search_fields = ("report__name", "target")

@admin.register(ReportSubscription)
class ReportSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("id", "report", "user", "format", "schedule_cron", "is_active")
    list_filter = ("format", "is_active")
    search_fields = ("report__name", "user__username")
