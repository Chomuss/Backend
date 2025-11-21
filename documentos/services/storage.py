from __future__ import annotations

from dataclasses import dataclass

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils.crypto import get_random_string

@dataclass
class StorageResult:
    ok: bool
    path: str | None = None
    detail: str = ""

def make_content_file(raw: bytes, name: str) -> ContentFile:
    """
    Envuelve bytes en un ContentFile con nombre.
    """
    cf = ContentFile(raw)
    cf.name = name
    return cf

def save_bytes(raw: bytes, *, base_dir: str = "documentos/tmp", filename: str | None = None) -> StorageResult:
    """
    Guarda bytes en el storage por defecto y retorna la ruta.
    Útil si quieres persistir previos temporales (no obligatorio para FileField).
    """
    try:
        fname = filename or f"{get_random_string(8)}.bin"
        path = default_storage.save(f"{base_dir}/{fname}", ContentFile(raw))
        return StorageResult(ok=True, path=path)
    except Exception as e:
        return StorageResult(ok=False, detail=str(e))

def delete_path(path: str) -> bool:
    try:
        if default_storage.exists(path):
            default_storage.delete(path)
        return True
    except Exception:
        return False
