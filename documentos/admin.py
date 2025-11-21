from __future__ import annotations

import csv
from io import StringIO

from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils.html import format_html
from django.utils.timezone import localtime

from .models.domain import (
    DocumentTemplate,
    Folder,
    Document,
    DocumentVersion,
    StorageAsset,
)


# =========================
# Inlines
# =========================
class DocumentVersionInline(admin.TabularInline):
    model = DocumentVersion
    extra = 0
    fields = ("number", "file", "file_mime", "file_size", "checksum", "created_by", "created_at", "comment")
    readonly_fields = ("created_at",)
    show_change_link = True


# =========================
# Templates
# =========================
@admin.register(DocumentTemplate)
class DocumentTemplateAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "engine", "is_active", "created_at")  # Eliminar slug y output_mime
    list_filter = ("engine", "is_active", "created_at")
    search_fields = ("name", "description") 
    ordering = ("code",) 
    readonly_fields = ("created_at", "updated_at")


# =========================
# Folders
# =========================
@admin.register(Folder)
class FolderAdmin(admin.ModelAdmin):
    list_display = ("id", "path", "name", "parent", "is_active", "created_at")
    list_filter = ("is_active", "created_at")
    search_fields = ("name", "path")  # Eliminar slug si no existe
    ordering = ("path",)
    readonly_fields = ("created_at", "updated_at")


# =========================
# Documents
# =========================
@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "template_badge",
        "folder_path",
        "status_badge",
        "file_size",
        "created_by",
        "created_at",
    )
    list_filter = ("status", "created_at", "template")
    search_fields = ("title", "template__slug", "folder__path", "checksum")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at", "checksum", "file_mime", "file_size")
    inlines = [DocumentVersionInline]

    @admin.display(description="Plantilla", ordering="template__slug")
    def template_badge(self, obj: Document):
        if not obj.template_id:
            return "-"
        return format_html(
            '<span style="background:#eef;padding:2px 6px;border-radius:4px;">{}</span>',
            obj.template.slug,
        )

    @admin.display(description="Carpeta", ordering="folder__path")
    def folder_path(self, obj: Document):
        return obj.folder.path if obj.folder_id else "-"

    @admin.display(description="Estado", ordering="status")
    def status_badge(self, obj: Document):
        color = {"PENDING": "#999", "RENDERED": "#5cb85c", "FAILED": "#d9534f"}.get(obj.status, "#428bca")
        return format_html(
            '<span style="color:#fff;background:{};padding:2px 6px;border-radius:4px;">{}</span>',
            color,
            obj.status,
        )


# =========================
# Versions
# =========================
@admin.register(DocumentVersion)
class DocumentVersionAdmin(admin.ModelAdmin):
    list_display = ("id", "document", "number", "file_size", "file_mime", "checksum", "created_by", "created_at")
    list_filter = ("file_mime", "created_at")
    search_fields = ("document__title", "checksum")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")


# =========================
# Assets
# =========================
@admin.register(StorageAsset)
class StorageAssetAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "tag", "file_size", "file_mime", "checksum", "created_at")  # Cambiar size a file_size y mime a file_mime
    list_filter = ("tag", "file_mime", "created_at")
    search_fields = ("name", "tag", "checksum")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")
