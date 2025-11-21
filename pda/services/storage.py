from __future__ import annotations

import os
import unicodedata
from dataclasses import dataclass

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils.crypto import get_random_string
from django.utils import timezone


@dataclass
class StoreResult:
    ok: bool
    path: str = ""
    detail: str = ""


def _slugify_filename(name: str) -> str:
    if not name:
        return get_random_string(8)
    base = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    base = base.replace(" ", "-")
    return "".join(ch for ch in base if ch.isalnum() or ch in "-_.").strip("._") or get_random_string(8)


def save_bytes(*, folder: str, filename: str, data: bytes) -> StoreResult:
    """
    Guarda bytes en el storage por defecto bajo 'pda/<folder>/<YYYY/MM>/'.
    Devuelve la ruta en el storage.
    """
    try:
        ts = timezone.localtime()
        safe = _slugify_filename(filename)
        path = os.path.join("pda", folder, f"{ts:%Y/%m}", f"{get_random_string(6)}-{safe}")
        saved = default_storage.save(path, ContentFile(data))
        return StoreResult(True, path=saved)
    except Exception as ex:
        return StoreResult(False, detail=str(ex))
