from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from mensajeria.models.domain import Contact


def _set_if_has(obj: Any, field: str, value: Any, updates: list[str]):
    if value is None:
        return
    if hasattr(obj, field):
        setattr(obj, field, value)
        updates.append(field)


def _parse_bool(v: Any) -> Optional[bool]:
    if v is None:
        return None
    s = str(v).strip().lower()
    if s in {"1", "true", "t", "yes", "y", "si", "sí"}:
        return True
    if s in {"0", "false", "f", "no", "n"}:
        return False
    return None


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
    help = "Importa contactos desde CSV/XLSX. Deduplica por email/phone. Campos sugeridos: email, phone, name/first_name/last_name, tags, active"

    def add_arguments(self, parser):
        parser.add_argument("path", type=str, help="Ruta del archivo CSV/XLSX")
        parser.add_argument("--update", action="store_true", help="Actualiza contactos existentes")
        parser.add_argument("--tags", type=str, default="", help="Tags adicionales separados por coma")
        parser.add_argument("--dry-run", action="store_true", help="No persiste cambios")
        parser.add_argument("--limit", type=int, default=0, help="Límite de filas a procesar (0=sin límite)")

    @transaction.atomic
    def handle(self, *args, **opts):
        path = Path(opts["path"])
        if not path.exists():
            raise CommandError(f"Archivo no encontrado: {path}")
        ext = path.suffix.lower()
        rows = _read_csv(path) if ext in {".csv"} else _read_xlsx(path) if ext in {".xlsx", ".xlsm"} else None
        if rows is None:
            raise CommandError("Extensión soportada: .csv, .xlsx")

        add_tags = [t.strip() for t in (opts["tags"] or "").split(",") if t.strip()]
        allow_update = bool(opts["update"])
        dry_run = bool(opts["dry_run"])
        limit = int(opts["limit"] or 0)

        created, updated, skipped = 0, 0, 0

        for idx, r in enumerate(rows, start=1):
            if limit and idx > limit:
                break

            email = (r.get("email") or "").strip().lower() or None
            phone = (r.get("phone") or "").strip() or None

            if not email and not phone:
                skipped += 1
                continue

            obj = None
            if email and hasattr(Contact, "email"):
                obj = Contact.objects.filter(email__iexact=email).first()
            if not obj and phone and hasattr(Contact, "phone"):
                obj = Contact.objects.filter(phone=phone).first()

            payload_tags = []
            tags_val = r.get("tags")
            if tags_val:
                try:
                    if isinstance(tags_val, str) and tags_val.strip().startswith("["):
                        payload_tags = json.loads(tags_val)
                    else:
                        payload_tags = [t.strip() for t in str(tags_val).split(",") if t.strip()]
                except Exception:
                    payload_tags = []
            all_tags = sorted({*payload_tags, *add_tags})

            if obj is None:
                obj = Contact()
                updates: list[str] = []
                _set_if_has(obj, "email", email, updates)
                _set_if_has(obj, "phone", phone, updates)
                _set_if_has(obj, "name", r.get("name"), updates)
                _set_if_has(obj, "first_name", r.get("first_name"), updates)
                _set_if_has(obj, "last_name", r.get("last_name"), updates)
                _set_if_has(obj, "source", r.get("source"), updates)
                active = _parse_bool(r.get("active"))
                if active is not None and hasattr(obj, "active"):
                    obj.active = active
                    updates.append("active")
                obj.save() if not dry_run else None
                if hasattr(obj, "tags") and isinstance(getattr(obj, "tags"), list):
                    obj.tags = all_tags
                    if not dry_run:
                        obj.save(update_fields=["tags"])
                created += 1
            else:
                if not allow_update:
                    skipped += 1
                    continue
                updates = []
                for field in ("name", "first_name", "last_name", "source"):
                    v = r.get(field)
                    if v:
                        _set_if_has(obj, field, v, updates)
                active = _parse_bool(r.get("active"))
                if active is not None and hasattr(obj, "active"):
                    obj.active = active
                    updates.append("active")
                if updates and not dry_run:
                    obj.save(update_fields=list(set(updates)))
                if hasattr(obj, "tags") and isinstance(getattr(obj, "tags"), list) and all_tags:
                    merged = sorted(set((obj.tags or [])) | set(all_tags))
                    if merged != (obj.tags or []):
                        obj.tags = merged
                        if not dry_run:
                            obj.save(update_fields=["tags"])
                updated += 1

        self.stdout.write(self.style.SUCCESS(f"OK - created={created} updated={updated} skipped={skipped} dry_run={dry_run}"))
