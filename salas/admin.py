from __future__ import annotations

from django.contrib import admin

from .models.domain import Space, SpaceClosure, Booking, OccupancyLog


@admin.register(Space)
class SpaceAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "kind", "building", "floor", "capacity", "is_active", "created_at")
    list_filter = ("kind", "is_active", "building", "floor")
    search_fields = ("code", "name", "building", "floor")
    ordering = ("code",)
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        (None, {"fields": ("code", "name", "kind", "capacity", "is_active")}),
        ("Ubicación", {"fields": ("building", "floor")}),
        ("Metadatos", {"fields": ("features", "notes")}),
        ("Timestamps", {"fields": ("created_at", "updated_at")}),
    )


@admin.register(SpaceClosure)
class SpaceClosureAdmin(admin.ModelAdmin):
    list_display = ("space", "starts_at", "ends_at", "reason", "created_at")
    list_filter = ("space",)
    search_fields = ("space__code", "reason")
    ordering = ("-starts_at",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "space",
        "title",
        "status",
        "start_at",
        "end_at",
        "occupant_count",
        "created_by",
        "created_at",
    )
    list_filter = ("status", "space", "created_by")
    search_fields = ("title", "purpose", "space__code", "created_by__username")
    ordering = ("-start_at", "-id")
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        (None, {"fields": ("space", "title", "purpose", "status")}),
        ("Agenda", {"fields": ("start_at", "end_at", "layout", "occupant_count")}),
        ("Autorización", {"fields": ("created_by", "notes")}),
        ("Archivo", {"fields": ("is_deleted",)}),
        ("Timestamps", {"fields": ("created_at", "updated_at")}),
    )


@admin.register(OccupancyLog)
class OccupancyLogAdmin(admin.ModelAdmin):
    list_display = ("id", "space", "start_at", "end_at", "measured_count", "source", "created_at")
    list_filter = ("space", "source")
    search_fields = ("space__code",)
    ordering = ("-start_at", "-id")
    readonly_fields = ("created_at", "updated_at")
