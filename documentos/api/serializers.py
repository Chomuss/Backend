from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from ..models.domain import (
    DocumentTemplate, Document, DocumentVersion, Folder, StorageAsset
)
from ..services import commands as cmd
from ..policies import can_manage_templates, can_edit_document

User = get_user_model()

# -------------------------------
# Helpers
# -------------------------------
def _ensure_ok(res: cmd.CommandResult):
    if not res.ok:
        raise ValidationError(res.detail or "Operación no permitida.")
    return res.data


# ======================================================
# TEMPLATES
# ======================================================
class DocumentTemplateReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentTemplate
        fields = [
            "id", "slug", "name", "engine", "output_mime", "filename",
            "body", "created_at", "updated_at",
        ]
        read_only_fields = fields


class DocumentTemplateWriteSerializer(serializers.Serializer):
    slug = serializers.SlugField(max_length=64)
    name = serializers.CharField(max_length=140)
    engine = serializers.CharField(required=False, default="DJANGO")
    output_mime = serializers.CharField(required=False, allow_blank=True, default="")
    filename = serializers.CharField(required=False, allow_blank=True, default="")
    body = serializers.CharField()

    def create(self, validated_data):
        request = self.context.get("request")
        if not can_manage_templates(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para crear plantillas.")
        return _ensure_ok(cmd.create_template(**validated_data))

    def update(self, instance: DocumentTemplate, validated_data):
        request = self.context.get("request")
        if not can_manage_templates(getattr(request, "user", None)):
            raise ValidationError("Sin permiso para editar plantillas.")
        return _ensure_ok(cmd.update_template(template_id=instance.id, patch=validated_data))


# ======================================================
# FOLDERS
# ======================================================
class FolderReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Folder
        fields = ["id", "parent", "name", "path", "created_at", "updated_at"]
        read_only_fields = fields


class FolderWriteSerializer(serializers.Serializer):
    parent_id = serializers.IntegerField(required=False, allow_null=True)
    name = serializers.CharField(max_length=120)

    def create(self, validated_data):
        return _ensure_ok(cmd.create_folder(**validated_data))

    def update(self, instance: Folder, validated_data):
        return _ensure_ok(cmd.update_folder(folder_id=instance.id, patch=validated_data))


# ======================================================
# DOCUMENTS
# ======================================================
class DocumentVersionReadSerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = DocumentVersion
        fields = [
            "id", "document", "number",
            "file", "file_mime", "file_size", "checksum",
            "comment", "created_by", "created_by_username",
            "created_at",
        ]
        read_only_fields = fields


class DocumentReadSerializer(serializers.ModelSerializer):
    author_username = serializers.CharField(source="author.username", read_only=True)
    template_slug = serializers.CharField(source="template.slug", read_only=True)
    folder_name = serializers.CharField(source="folder.name", read_only=True)
    versions_count = serializers.IntegerField(source="versions.count", read_only=True)

    class Meta:
        model = Document
        fields = [
            "id", "title", "template", "template_slug",
            "context", "status",
            "file", "file_mime", "file_size", "checksum",
            "folder", "folder_name",
            "author", "author_username",
            "created_at", "updated_at",
            "versions_count",
        ]
        read_only_fields = fields


class DocumentCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=140)
    template_id = serializers.IntegerField()
    context = serializers.JSONField(required=False)
    folder_id = serializers.IntegerField(required=False, allow_null=True)

    def create(self, validated_data):
        request = self.context.get("request")
        author = getattr(request, "user", None)
        res = cmd.create_document(
            title=validated_data["title"],
            template_id=validated_data["template_id"],
            context=validated_data.get("context", {}),
            folder_id=validated_data.get("folder_id"),
            author=author,
        )
        return _ensure_ok(res)


class DocumentUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=140, required=False)
    context = serializers.JSONField(required=False)
    folder_id = serializers.IntegerField(required=False, allow_null=True)

    def update(self, instance: Document, validated_data):
        request = self.context.get("request")
        if not can_edit_document(getattr(request, "user", None), instance):
            raise ValidationError("Sin permiso para editar este documento.")
        return _ensure_ok(cmd.update_document(document_id=instance.id, patch=validated_data))


class DocumentRenderSerializer(serializers.Serializer):
    suggested_name = serializers.CharField(required=False, allow_blank=True, default="")
    snapshot = serializers.BooleanField(required=False, default=True)

    def save(self, **kwargs):
        doc: Document = self.context["document"]
        request = self.context.get("request")
        if not can_edit_document(getattr(request, "user", None), doc):
            raise ValidationError("Sin permiso para renderizar este documento.")
        return _ensure_ok(
            cmd.render_document(
                document_id=doc.id,
                suggested_name=self.validated_data.get("suggested_name") or None,
                snapshot=self.validated_data.get("snapshot", True),
                actor=getattr(request, "user", None),
            )
        )


# ======================================================
# STORAGE ASSETS
# ======================================================
class StorageAssetReadSerializer(serializers.ModelSerializer):
    uploaded_by_username = serializers.CharField(source="uploaded_by.username", read_only=True)

    class Meta:
        model = StorageAsset
        fields = [
            "id", "code", "name", "file", "file_mime", "file_size",
            "checksum", "tag", "uploaded_by", "uploaded_by_username",
            "created_at",
        ]
        read_only_fields = fields


class StorageAssetUploadSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=64)
    name = serializers.CharField(max_length=140)
    tag = serializers.CharField(required=False, allow_blank=True, default="")
    file = serializers.FileField()

    def create(self, validated_data):
        request = self.context.get("request")
        res = cmd.upload_asset(
            code=validated_data["code"],
            name=validated_data["name"],
            tag=validated_data.get("tag", ""),
            file=validated_data["file"],
            uploaded_by=getattr(request, "user", None),
        )
        return _ensure_ok(res)

# --- NUEVO: mover documento de carpeta ---
class DocumentMoveSerializer(serializers.Serializer):
    folder_id = serializers.IntegerField(required=False, allow_null=True)

    def save(self, **kwargs):
        doc: Document = self.context["document"]
        request = self.context.get("request")
        if not can_edit_document(getattr(request, "user", None), doc):
            raise ValidationError("Sin permiso para mover este documento.")
        payload = {"folder_id": self.validated_data.get("folder_id")}
        return _ensure_ok(cmd.update_document(document_id=doc.id, patch=payload))

# --- NUEVO: adjuntar/actualizar archivo binario del documento ---
class DocumentAttachSerializer(serializers.Serializer):
    file = serializers.FileField()
    file_mime = serializers.CharField(required=False, allow_blank=True, default="")
    snapshot = serializers.BooleanField(required=False, default=False)
    comment = serializers.CharField(required=False, allow_blank=True, default="Adjunto manual")

    def save(self, **kwargs):
        doc: Document = self.context["document"]
        request = self.context.get("request")
        if not can_edit_document(getattr(request, "user", None), doc):
            raise ValidationError("Sin permiso para adjuntar a este documento.")

        f = self.validated_data["file"]
        mime = self.validated_data.get("file_mime", "") or getattr(f, "content_type", "") or ""
        doc.mark_rendered(django_file=f, mime=mime)

        if self.validated_data.get("snapshot", False):
            doc.snapshot_version(actor=getattr(request, "user", None), comment=self.validated_data.get("comment", ""))
        return doc
