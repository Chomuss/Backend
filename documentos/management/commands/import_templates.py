from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable

from django.core.management.base import BaseCommand, CommandError

from ...models.domain import DocumentTemplate
from ...services import commands as cmd


def _read_text(path: Path) -> str:
    with path.open("r", encoding="utf-8") as f:
        return f.read()


def _default_mime(p: Path) -> str:
    if p.suffix.lower() in {".html", ".htm"}:
        return "text/html"
    if p.suffix.lower() in {".txt", ".md"}:
        return "text/plain"
    return "application/octet-stream"


def _upsert_template(payload: Dict[str, Any]) -> DocumentTemplate:
    """
    Usa cmd.create_template/update_template/upsert_template si existen,
    de lo contrario hace un upsert simple vía ORM.
    """
    if hasattr(cmd, "upsert_template"):
        res = cmd.upsert_template(**payload)
        if not res.ok:
            raise CommandError(res.detail or "No se pudo importar la plantilla.")
        return res.data
    if hasattr(cmd, "create_template"):
        slug = payload["slug"]
        existing = DocumentTemplate.objects.filter(slug=slug, is_deleted=False).first()
        if existing and hasattr(cmd, "update_template"):
            res = cmd.update_template(existing.id, **payload)
            if not res.ok:
                raise CommandError(res.detail or "No se pudo actualizar la plantilla.")
            return res.data
        res = cmd.create_template(**payload)
        if not res.ok:
            raise CommandError(res.detail or "No se pudo crear la plantilla.")
        return res.data

    obj, _ = DocumentTemplate.objects.update_or_create(
        slug=payload["slug"],
        defaults={
            "name": payload.get("name", payload["slug"]),
            "engine": payload.get("engine", "DJANGO"),
            "output_mime": payload.get("output_mime", "text/plain"),
            "filename": payload.get("filename", f"{payload['slug']}.txt"),
            "body": payload.get("body", ""),
            "is_active": payload.get("is_active", True),
        },
    )
    return obj


class Command(BaseCommand):
    help = "Importa plantillas de documentos desde un JSON o un directorio de archivos."

    def add_arguments(self, parser):
        parser.add_argument("--json", dest="json_path", help="Ruta a archivo JSON (lista de plantillas).")
        parser.add_argument("--dir", dest="dir_path", help="Directorio con archivos .html/.txt/.md a importar.")
        parser.add_argument("--engine", dest="engine", default="DJANGO", help="Motor por defecto (DJANGO).")
        parser.add_argument("--mime", dest="mime", default=None, help="MIME por defecto (auto si no se indica).")
        parser.add_argument("--active", dest="is_active", action="store_true", help="Marcar como activas.")
        parser.add_argument("--prefix", dest="prefix", default="", help="Prefijo opcional para slug.")
        parser.add_argument("--dry-run", action="store_true", help="No guarda, solo muestra.")

    def handle(self, *args, **opts):
        json_path = opts.get("json_path")
        dir_path = opts.get("dir_path")
        engine = (opts.get("engine") or "DJANGO").upper()
        default_mime = opts.get("mime")
        is_active = bool(opts.get("is_active"))
        prefix = opts.get("prefix") or ""
        dry = bool(opts.get("dry_run"))

        if not json_path and not dir_path:
            raise CommandError("Debes indicar --json o --dir.")

        total, created, updated = 0, 0, 0

        if json_path:
            p = Path(json_path)
            if not p.exists():
                raise CommandError(f"No existe el archivo JSON: {p}")
            data = json.loads(_read_text(p))
            templates: Iterable[dict] = data if isinstance(data, list) else [data]
            for t in templates:
                total += 1
                slug = prefix + t["slug"]
                payload = {
                    "slug": slug,
                    "name": t.get("name", slug),
                    "engine": t.get("engine", engine),
                    "output_mime": t.get("output_mime") or default_mime or "text/plain",
                    "filename": t.get("filename") or f"{slug}.txt",
                    "body": t.get("body") or "",
                    "is_active": t.get("is_active", is_active or True),
                }
                self.stdout.write(f"- import {slug} ({payload['engine']})")
                if dry:
                    continue
                exists = DocumentTemplate.objects.filter(slug=slug).exists()
                _upsert_template(payload)
                created += 0 if exists else 1
                updated += 1 if exists else 0

        if dir_path:
            d = Path(dir_path)
            if not d.exists() or not d.is_dir():
                raise CommandError(f"No existe el directorio: {d}")
            for f in d.iterdir():
                if not f.is_file() or f.suffix.lower() not in {".html", ".htm", ".txt", ".md"}:
                    continue
                total += 1
                slug = prefix + f.stem.lower().replace(" ", "-")
                mime = default_mime or _default_mime(f)
                body = _read_text(f)
                payload = {
                    "slug": slug,
                    "name": f.stem,
                    "engine": engine,
                    "output_mime": mime,
                    "filename": f.name,
                    "body": body,
                    "is_active": is_active or True,
                }
                self.stdout.write(f"- import {slug} ({engine}) from {f.name}")
                if dry:
                    continue
                exists = DocumentTemplate.objects.filter(slug=slug).exists()
                _upsert_template(payload)
                created += 0 if exists else 1
                updated += 1 if exists else 0

        self.stdout.write(self.style.SUCCESS(f"OK • total={total} created={created} updated={updated}"))
