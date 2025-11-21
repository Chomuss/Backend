from __future__ import annotations

from pathlib import Path
from typing import Tuple
from django.conf import settings

class LocalStorage:
    """Almacena archivos bajo MEDIA_ROOT/exports/reportes y construye URLs públicas si hay MEDIA_URL."""

    def base_dir(self) -> Path:
        root = getattr(settings, "MEDIA_ROOT", getattr(settings, "BASE_DIR", "."))
        path = Path(root) / "exports" / "reportes"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def save(self, path: str, content_path: Path) -> Tuple[str, str]:
        out = self.base_dir() / path
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            content_path.replace(out)
        except Exception:
            out.write_bytes(content_path.read_bytes())
        url = ""
        media_url = getattr(settings, "MEDIA_URL", "")
        if media_url:
            url = f"{media_url.rstrip('/')}/exports/reportes/{path}"
        return str(out), url
