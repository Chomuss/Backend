from __future__ import annotations

import logging
from typing import Optional

from django.db import transaction

from ..models.domain import Document, DocumentVersion, Folder, StorageAsset
from ..services import commands as cmd

logger = logging.getLogger(__name__)


# -------------------------------------------
# Helpers de locking 
# -------------------------------------------
def _try_lock(name: str, owner: str, ttl: int = 300) -> bool:
    try:
        from core.models.domain import CoreLock
    except Exception:
        return True  
    res = CoreLock.try_acquire(name=name, owner=owner, ttl_seconds=ttl)
    if not res.ok:
        logger.info("[DOC] %s: %s", name, res.detail)
    return bool(res.ok)


def _release_lock(name: str, owner: Optional[str] = None):
    try:
        from core.models.domain import CoreLock
    except Exception:
        return
    try:
        CoreLock.release(name=name, owner=owner)
    except Exception:
        pass


# -------------------------------------------
# Procesos
# -------------------------------------------
def re_render_pending(limit: int = 50, owner: str = "worker"):
    """
    Vuelve a renderizar documentos en estado PENDING/FAILED (intento) sin archivo.
    """
    lock = f"docs:re_render_pending"
    if not _try_lock(lock, owner, ttl=300):
        return {"ok": False, "detail": "Lock en uso"}
    try:
        qs = Document.objects.filter(status__in=("PENDING", "FAILED"))
        qs = qs.filter(file="") | qs.filter(file__isnull=True)  # sin archivo
        ids = list(qs.order_by("created_at").values_list("id", flat=True)[:limit])

        ok, err = 0, 0
        for doc_id in ids:
            try:
                res = cmd.render_document(document_id=doc_id, suggested_name=None, snapshot=True)
                if res.ok:
                    ok += 1
                else:
                    err += 1
            except Exception as e:
                logger.exception("[DOC] Error render %s: %s", doc_id, e)
                err += 1
        return {"ok": True, "rendered": ok, "failed": err}
    finally:
        _release_lock(lock, owner)


def reconcile_versions(owner: str = "worker"):
    """
    Asegura numeración continua de versiones por documento.
    """
    lock = "docs:reconcile_versions"
    if not _try_lock(lock, owner, ttl=300):
        return {"ok": False, "detail": "Lock en uso"}
    try:
        fixed = 0
        for doc_id in Document.objects.values_list("id", flat=True):
            with transaction.atomic():
                versions = list(
                    DocumentVersion.objects.filter(document_id=doc_id).order_by("created_at", "id")
                )
                changed = False
                for i, v in enumerate(versions, start=1):
                    if v.number != i:
                        v.number = i
                        v.save(update_fields=["number"])
                        changed = True
                if changed:
                    fixed += 1
        return {"ok": True, "documents_fixed": fixed}
    finally:
        _release_lock(lock, owner)


def backfill_metadata(owner: str = "worker"):
    """
    Completa mime/size/checksum faltantes para documentos, versiones y assets.
    Se apoya en señales pre_save para calcular metadatos.
    """
    lock = "docs:backfill_meta"
    if not _try_lock(lock, owner, ttl=600):
        return {"ok": False, "detail": "Lock en uso"}
    try:
        n_docs = n_vers = n_assets = 0
        # Documentos
        for d in Document.objects.all():
            if (not d.file_mime or not d.file_size or not d.checksum) and d.file:
                d.save(update_fields=["file_mime", "file_size", "checksum", "updated_at"])
                n_docs += 1
        # Versiones
        for v in DocumentVersion.objects.all():
            if (not v.file_mime or not v.file_size or not v.checksum) and v.file:
                v.save(update_fields=["file_mime", "file_size", "checksum", "updated_at"])
                n_vers += 1
        # Activos
        for a in StorageAsset.objects.all():
            if (not a.file_mime or not a.file_size or not a.checksum) and a.file:
                a.save(update_fields=["file_mime", "file_size", "checksum", "updated_at"])
                n_assets += 1
        return {"ok": True, "docs": n_docs, "versions": n_vers, "assets": n_assets}
    finally:
        _release_lock(lock, owner)


def rebuild_folder_paths(owner: str = "worker"):
    """
    Recalcula el path de todas las carpetas (útil tras importaciones).
    """
    lock = "docs:rebuild_paths"
    if not _try_lock(lock, owner, ttl=300):
        return {"ok": False, "detail": "Lock en uso"}
    try:
        for f in Folder.objects.select_related("parent").all():
            f.save(update_fields=["path", "updated_at"])
        return {"ok": True}
    finally:
        _release_lock(lock, owner)
