from __future__ import annotations

import hashlib
import mimetypes
from typing import Optional

from django.db.models.signals import pre_save, post_delete, post_save
from django.dispatch import receiver

from models.domain import Folder, Document, DocumentVersion, StorageAsset


# ----------------------------
# Helpers
# ----------------------------
def _compute_checksum(file_field) -> Optional[str]:
    if not file_field or not getattr(file_field, "name", None):
        return None
    h = hashlib.sha256()
    try:
        for chunk in file_field.chunks():
            h.update(chunk)
        return h.hexdigest()
    except Exception:
        try:
            file_field.open("rb")
            while True:
                data = file_field.read(8192)
                if not data:
                    break
                h.update(data)
            return h.hexdigest()
        except Exception:
            return None
        finally:
            try:
                file_field.close()
            except Exception:
                pass


def _guess_mime(name: str | None) -> str:
    if not name:
        return "application/octet-stream"
    return mimetypes.guess_type(name)[0] or "application/octet-stream"


# ----------------------------
# Folder: path derivado
# ----------------------------
@receiver(pre_save, sender=Folder)
def set_folder_path(sender, instance: Folder, **kwargs):
    if instance.parent_id:
        parent = instance.parent
        base = getattr(parent, "path", "") or parent.name
        instance.path = f"{base}/{instance.name}"
    else:
        instance.path = instance.name


# ----------------------------
# Document: metadata del archivo
# ----------------------------
@receiver(pre_save, sender=Document)
def set_document_file_meta(sender, instance: Document, **kwargs):
    if instance.file and getattr(instance.file, "name", None):
        if not instance.file_mime:
            instance.file_mime = _guess_mime(instance.file.name)
        try:
            instance.file_size = int(getattr(instance.file, "size", 0)) or instance.file.size
        except Exception:
            instance.file_size = 0
        instance.checksum = _compute_checksum(instance.file) or instance.checksum


@receiver(post_delete, sender=Document)
def delete_document_file(sender, instance: Document, **kwargs):
    try:
        if instance.file:
            instance.file.delete(save=False)
    except Exception:
        pass


# ----------------------------
# DocumentVersion: metadata + numeración si falta
# ----------------------------
@receiver(pre_save, sender=DocumentVersion)
def set_version_file_meta(sender, instance: DocumentVersion, **kwargs):
    if instance.file and getattr(instance.file, "name", None):
        if not instance.file_mime:
            instance.file_mime = _guess_mime(instance.file.name)
        try:
            instance.file_size = int(getattr(instance.file, "size", 0)) or instance.file.size
        except Exception:
            instance.file_size = 0
        instance.checksum = _compute_checksum(instance.file) or instance.checksum


@receiver(post_save, sender=DocumentVersion)
def ensure_version_number(sender, instance: DocumentVersion, created: bool, **kwargs):
    if created and not instance.number:
        from django.db.models import Max 
        n_max = (
            DocumentVersion.objects.filter(document_id=instance.document_id)
            .exclude(id=instance.id)
            .aggregate(mx=Max("number"))
            .get("mx") or 0
        )
        instance.number = n_max + 1
        instance.save(update_fields=["number"])


@receiver(post_delete, sender=DocumentVersion)
def delete_version_file(sender, instance: DocumentVersion, **kwargs):
    try:
        if instance.file:
            instance.file.delete(save=False)
    except Exception:
        pass


# ----------------------------
# StorageAsset: metadata y limpieza
# ----------------------------
@receiver(pre_save, sender=StorageAsset)
def set_asset_file_meta(sender, instance: StorageAsset, **kwargs):
    if instance.file and getattr(instance.file, "name", None):
        if not instance.file_mime:
            instance.file_mime = _guess_mime(instance.file.name)
        try:
            instance.file_size = int(getattr(instance.file, "size", 0)) or instance.file.size
        except Exception:
            instance.file_size = 0
        instance.checksum = _compute_checksum(instance.file) or instance.checksum


@receiver(post_delete, sender=StorageAsset)
def delete_asset_file(sender, instance: StorageAsset, **kwargs):
    try:
        if instance.file:
            instance.file.delete(save=False)
    except Exception:
        pass
