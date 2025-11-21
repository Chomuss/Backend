from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, Iterable

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from mensajeria.models.domain import MessageTemplate


def _read_csv(path: Path) -> Iterable[Dict[str, Any]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            yield {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items()}


def _read_xlsx(path: Path) -> Iterable[Dict[str, Any]]:
    try:
        from openpyxl import load_workbook
    except Exception as e:
        raise CommandError("Para XLSX se requiere 'openpyxl' instalado.") from e
    wb = load_workbook(filename=str(path), read_only=True)
    ws = wb.active
    headers = [str(c.value).strip() for c in next(ws.iter_rows(min_row=1, max_row=1))]
    for row in ws.iter_rows(min_row=2, values_only=True):
        d = {}
        for i, h in enumerate(headers):
            d[h] = row[i]
        yield d


class Command(BaseCommand):
    help = "Importa/actualiza plantillas (MessageTemplate) desde CSV/XLSX. Columnas: code, name, channel, subject, body, locale, is_active"

    def add_arguments(self, parser):
        parser.add_argument("path", type=str, help="Ruta del CSV/XLSX")
        parser.add_argument("--update", action="store_true", help="Actualiza si existe mismo code")
        parser.add_argument("--locale", type=str, default="", help="Forzar locale si no viene en archivo")
        parser.add_argument("--dry-run", action="store_true")

    @transaction.atomic
    def handle(self, *args, **opts):
        path = Path(opts["path"])
        if not path.exists():
            raise CommandError(f"Archivo no encontrado: {path}")
        ext = path.suffix.lower()
        rows = _read_csv(path) if ext in {".csv"} else _read_xlsx(path) if ext in {".xlsx", ".xlsm"} else None
        if rows is None:
            raise CommandError("Extensión soportada: .csv, .xlsx")

        allow_update = bool(opts["update"])
        default_locale = (opts["locale"] or "").strip() or None
        dry_run = bool(opts["dry_run"])

        created = updated = skipped = 0

        for r in rows:
            code = (r.get("code") or "").strip()
            if not code:
                skipped += 1
                continue

            obj = MessageTemplate.objects.filter(code__iexact=code).first()
            data = {
                "name": (r.get("name") or "").strip() or code,
                "channel": (r.get("channel") or "").strip() or "EMAIL",
                "subject": (r.get("subject") or "").strip(),
                "body": (r.get("body") or "").strip(),
                "locale": (r.get("locale") or "").strip() or default_locale or "es-CL",
            }
            active_val = str(r.get("is_active") or "").strip().lower()
            is_active = active_val in {"1", "true", "t", "yes", "y", "si", "sí"}

            if obj is None:
                obj = MessageTemplate(code=code, **data)
                if hasattr(obj, "is_active"):
                    obj.is_active = is_active
                if not dry_run:
                    obj.save()
                created += 1
            else:
                if not allow_update:
                    skipped += 1
                    continue
                updates = []
                for f, v in data.items():
                    if hasattr(obj, f) and getattr(obj, f) != v:
                        setattr(obj, f, v)
                        updates.append(f)
                if hasattr(obj, "is_active") and obj.is_active != is_active:
                    obj.is_active = is_active
                    updates.append("is_active")
                if updates and not dry_run:
                    obj.save(update_fields=list(set(updates)))
                updated += 1

        self.stdout.write(self.style.SUCCESS(f"OK - created={created} updated={updated} skipped={skipped} dry_run={dry_run}"))
