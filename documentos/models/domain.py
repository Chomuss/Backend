from __future__ import annotations

from hashlib import sha256
from typing import Optional, Any

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from .managers import (
    DocumentTemplateManager,
    DocumentManager,
    DocumentVersionManager,
    DocumentShareLogManager,
)
from .constraints import (
    TEMPLATE_CONSTRAINTS,
    TEMPLATE_INDEXES,
    DOCUMENT_CONSTRAINTS,
    DOCUMENT_INDEXES,
    DOCVERSION_CONSTRAINTS,
    DOCVERSION_INDEXES,
    SHARELOG_CONSTRAINTS,
    SHARELOG_INDEXES,
)

# ======================================================
# Constantes 
# ======================================================
TEMPLATE_FORMATS = ("JINJA_HTML", "JINJA_TXT", "DOCX", "XLSX", "PDF", "MD")
RENDER_ENGINES = ("JINJA", "DOCX_MAILMERGE", "WKHTMLTOPDF", "WEASYPRINT", "NOP")

DOC_STATUSES = ("DRAFT", "PENDING", "RENDERED", "FAILED", "ARCHIVED")
VISIBILITY_SCOPES = ("INTERNAL", "COURSE_TEAM", "GUARDIANS", "PUBLIC")

SHARE_CHANNELS = ("PORTAL", "EMAIL", "DOWNLOAD", "EXTERNAL_LINK")


# ======================================================
# Bases
# ======================================================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteModel(models.Model):
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False):
        if self.is_deleted:
            return
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at"])

    def hard_delete(self, using=None):
        super().delete(using=using) 


# ======================================================
# Utilidades upload_to
# ======================================================
def template_upload_to(instance: "DocumentTemplate", filename: str) -> str:
    ts = timezone.localtime()
    return f"documentos/templates/{instance.code}/{ts:%Y/%m}/{filename}"


def document_upload_to(instance: "Document", filename: str) -> str:
    ts = timezone.localtime()
    return f"documentos/items/{instance.id or 'new'}/{ts:%Y/%m}/{filename}"


def version_upload_to(instance: "DocumentVersion", filename: str) -> str:
    ts = timezone.localtime()
    return f"documentos/items/{instance.document_id}/versions/v{instance.number}/{ts:%Y/%m}/{filename}"


def asset_upload_to(instance: "StorageAsset", filename: str) -> str:
    ts = timezone.localtime()
    tag = instance.tag or "generic"
    code = instance.code or "asset"
    return f"documentos/assets/{tag}/{code}/{ts:%Y/%m}/{filename}"


# ======================================================
# Utilidad: checksum
# ======================================================
def _compute_sha256(django_file) -> str:
    h = sha256()
    if not django_file:
        return ""
    for chunk in django_file.chunks():
        h.update(chunk)
    return h.hexdigest()


# ======================================================
# Etiquetas
# ======================================================
class DocumentTag(TimeStampedModel):
    name = models.CharField(max_length=64, unique=True)
    slug = models.SlugField(max_length=72, unique=True)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "doc_tag"
        ordering = ("name",)
        indexes = [
            models.Index(fields=["active"], name="ix_doctag_active"),
        ]

    def __str__(self) -> str:
        return self.name


# ======================================================
# Carpetas
# ======================================================
class Folder(TimeStampedModel, SoftDeleteModel):
    """
    Carpeta jerárquica (path único). El path se calcula en services/commands.
    """
    parent = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="children"
    )
    name = models.CharField(max_length=120)
    path = models.CharField(max_length=360, unique=True, db_index=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "doc_folder"
        ordering = ("path",)
        indexes = [
            models.Index(fields=["parent"], name="ix_docfolder_parent"),
            models.Index(fields=["is_active"], name="ix_docfolder_active"),
        ]

    def __str__(self) -> str:
        return self.path or self.name


# ======================================================
# Activos de almacenamiento
# ======================================================
class StorageAsset(TimeStampedModel, SoftDeleteModel):
    """
    Binarios reutilizables (logos, sellos, fondos, PDFs base, etc).
    """
    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=140)
    tag = models.CharField(max_length=40, blank=True, default="", help_text="Agrupador opcional (logo, sello, etc).")

    file = models.FileField(upload_to=asset_upload_to)
    file_mime = models.CharField(max_length=80, blank=True, default="")
    file_size = models.PositiveIntegerField(default=0)
    checksum = models.CharField(max_length=64, blank=True, default="", db_index=True)

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="doc_assets_uploaded"
    )

    class Meta:
        db_table = "doc_asset"
        ordering = ("-created_at", "-id")
        indexes = [
            models.Index(fields=["code"], name="ix_docasset_code"),
            models.Index(fields=["tag"], name="ix_docasset_tag"),
            models.Index(fields=["created_at"], name="ix_docasset_created"),
        ]

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"

    def set_file(self, django_file, *, mime: str | None = None):
        """
        Helper simple para actualizar file + metadatos coherentes.
        """
        self.file = django_file
        self.file_mime = mime or getattr(django_file, "content_type", "") or self.file_mime
        self.file_size = getattr(django_file, "size", 0) or 0
        self.checksum = _compute_sha256(django_file)
        self.save(update_fields=["file", "file_mime", "file_size", "checksum", "updated_at"])


# ======================================================
# Plantillas
# ======================================================
class DocumentTemplate(TimeStampedModel, SoftDeleteModel):
    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=140)
    description = models.TextField(blank=True, default="")
    format = models.CharField(max_length=16, default="JINJA_HTML")
    engine = models.CharField(max_length=24, default="JINJA")
    file = models.FileField(upload_to=template_upload_to)
    default_context = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    current_version = models.PositiveIntegerField(default=1)

    objects = DocumentTemplateManager()

    class Meta:
        db_table = "doc_template"
        ordering = ("code",)
        constraints = TEMPLATE_CONSTRAINTS
        indexes = TEMPLATE_INDEXES

    def __str__(self) -> str:
        return f"TPL#{self.code}"

    def clean(self):
        if self.format not in TEMPLATE_FORMATS:
            raise ValidationError("Formato de plantilla inválido.")
        if self.engine not in RENDER_ENGINES:
            raise ValidationError("Motor de render inválido.")

    @transaction.atomic
    def bump_version(self, *, actor: Optional[Any] = None, comment: str = "") -> "DocumentTemplate":
        """
        Incrementa versión y persiste una copia de seguridad en DocumentVersion
        anclada a una 'plantilla' especial (documento sintético).
        """
        doc, _ = Document.objects.get_or_create(
            template=self,
            title=f"[HIST] {self.name}",
            defaults={"status": "ARCHIVED", "visibility_scope": "INTERNAL"},
        )
        next_n = (doc.versions.aggregate(models.Max("number")).get("number__max") or 0) + 1
        DocumentVersion.objects.create(
            document=doc,
            number=next_n,
            file=self.file,
            file_mime=getattr(self.file, "content_type", "") or "",
            file_size=getattr(self.file, "size", 0) or 0,
            checksum=_compute_sha256(self.file),
            created_by=actor,
            comment=comment or f"Snapshot de plantilla v{self.current_version}",
        )
        self.current_version += 1
        self.save(update_fields=["current_version", "updated_at"])
        return self


# ======================================================
# Documento generado/gestión de archivos
# ======================================================
class Document(TimeStampedModel, SoftDeleteModel):
    template = models.ForeignKey(
        DocumentTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name="documents"
    )

    target_ct = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    target_id = models.PositiveIntegerField(null=True, blank=True)
    target_object = GenericForeignKey("target_ct", "target_id")

    title = models.CharField(max_length=180)
    status = models.CharField(max_length=16, default="DRAFT")
    visibility_scope = models.CharField(max_length=16, default="INTERNAL")

    context = models.JSONField(default=dict, blank=True)
    rendered_at = models.DateTimeField(null=True, blank=True)

    file = models.FileField(upload_to=document_upload_to, null=True, blank=True)
    file_mime = models.CharField(max_length=80, blank=True, default="")
    file_size = models.PositiveIntegerField(default=0)
    checksum = models.CharField(max_length=64, blank=True, default="")

    error_message = models.TextField(blank=True, default="")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="documents_created",
    )
    watchers = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="documents_watching"
    )
    tags = models.ManyToManyField(DocumentTag, blank=True, related_name="documents")

    objects = DocumentManager()

    class Meta:
        db_table = "doc_item"
        ordering = ("-created_at", "-id")
        constraints = DOCUMENT_CONSTRAINTS
        indexes = DOCUMENT_INDEXES

    def __str__(self) -> str:
        return f"DOC#{self.id} {self.title}"

    # ---- helpers estado/archivo ----
    def has_file(self) -> bool:
        return bool(self.file and getattr(self.file, "name", ""))

    def mark_pending(self):
        self.status = "PENDING"
        self.error_message = ""
        self.save(update_fields=["status", "error_message", "updated_at"])

    def mark_failed(self, detail: str):
        self.status = "FAILED"
        self.error_message = detail[:4000]
        self.save(update_fields=["status", "error_message", "updated_at"])

    def mark_rendered(self, *, django_file, mime: str = "", size: int | None = None):
        self.file = django_file
        self.file_mime = mime or getattr(django_file, "content_type", "") or self.file_mime
        self.file_size = size if size is not None else (getattr(django_file, "size", 0) or 0)
        self.checksum = _compute_sha256(django_file)
        self.rendered_at = timezone.now()
        self.status = "RENDERED"
        self.error_message = ""
        self.save(
            update_fields=[
                "file",
                "file_mime",
                "file_size",
                "checksum",
                "rendered_at",
                "status",
                "error_message",
                "updated_at",
            ]
        )

    @transaction.atomic
    def snapshot_version(self, *, actor: Optional[Any] = None, comment: str = "") -> "DocumentVersion":
        """
        Guarda el archivo actual como una nueva versión numerada.
        """
        next_n = (self.versions.aggregate(models.Max("number")).get("number__max") or 0) + 1
        ver = DocumentVersion.objects.create(
            document=self,
            number=next_n,
            file=self.file,
            file_mime=self.file_mime,
            file_size=self.file_size,
            checksum=self.checksum,
            created_by=actor,
            comment=comment,
        )
        return ver


# ======================================================
# Versionado de Documento
# ======================================================
class DocumentVersion(TimeStampedModel):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    file = models.FileField(upload_to=version_upload_to)
    file_mime = models.CharField(max_length=80, blank=True, default="")
    file_size = models.PositiveIntegerField(default=0)
    checksum = models.CharField(max_length=64, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="document_versions"
    )
    comment = models.CharField(max_length=200, blank=True, default="")

    objects = DocumentVersionManager()

    class Meta:
        db_table = "doc_item_version"
        ordering = ("-created_at",)
        constraints = DOCVERSION_CONSTRAINTS
        indexes = DOCVERSION_INDEXES
        unique_together = (("document", "number"),)

    def __str__(self) -> str:
        return f"DOC#{self.document_id} v{self.number}"


# ======================================================
# Compartición / Auditoría de envíos
# ======================================================
class DocumentShareLog(TimeStampedModel):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="share_logs")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="document_shares"
    )
    channel = models.CharField(max_length=20, default="DOWNLOAD")
    audience = models.JSONField(default=dict, blank=True)
    result_ok = models.BooleanField(default=True)
    result_detail = models.CharField(max_length=240, blank=True, default="")
    sent_at = models.DateTimeField(default=timezone.now)

    objects = DocumentShareLogManager()

    class Meta:
        db_table = "doc_share_log"
        ordering = ("-sent_at", "-id")
        constraints = SHARELOG_CONSTRAINTS
        indexes = SHARELOG_INDEXES

    def __str__(self) -> str:
        return f"SHARE doc={self.document_id} via {self.channel}"
