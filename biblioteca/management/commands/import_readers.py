from __future__ import annotations

import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction
from django.utils import timezone

from ...models.domain import Reader


def _read_rows(path: Path, *, encoding: str, delimiter: str):
    with path.open("r", encoding=encoding, newline="") as fh:
        reader = csv.DictReader(fh, delimiter=delimiter)
        for row in reader:
            yield row


class Command(BaseCommand):
    help = (
        "Importa/actualiza lectores por CSV (upsert por 'code' o 'document_id').\n"
        "Columnas sugeridas: code,full_name,email,phone,document_id,status,notes"
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("path", type=str, help="Ruta al CSV.")
        parser.add_argument("--delimiter", default=",", help="Delimitador CSV (por defecto ',').")
        parser.add_argument("--encoding", default="utf-8", help="Encoding (utf-8 por defecto).")
        parser.add_argument("--update-only", action="store_true", help="No crear, solo actualizar.")
        parser.add_argument("--default-status", default="ACTIVE", help="Estado por defecto (ACTIVE).")
        parser.add_argument("--dry-run", action="store_true", help="Simula sin escribir cambios.")

    @transaction.atomic
    def handle(self, *args, **opts):
        path = Path(opts["path"])
        if not path.exists():
            raise SystemExit(f"Archivo no encontrado: {path}")

        delimiter = str(opts["delimiter"])
        encoding = str(opts["encoding"])
        update_only = bool(opts["update_only"])
        default_status = str(opts["default_status"]).upper()
        dry_run = bool(opts["dry_run"])

        created = updated = skipped = 0

        for row in _read_rows(path, encoding=encoding, delimiter=delimiter):
            code = (row.get("code") or "").strip()
            doc = (row.get("document_id") or "").strip()
            name = (row.get("full_name") or "").strip()
            email = (row.get("email") or "").strip() or None
            phone = (row.get("phone") or "").strip() or None
            status = (row.get("status") or default_status).strip().upper()
            notes = (row.get("notes") or "").strip() or ""

            if not name or (not code and not doc):
                skipped += 1
                continue

            qs = Reader.objects.all()
            r = None
            if code:
                r = qs.filter(code=code).first()
            if not r and doc:
                r = qs.filter(document_id=doc).first()

            if not r and update_only:
                skipped += 1
                continue

            fields = dict(
                full_name=name[:140],
                email=email,
                phone=phone,
                status=status,
                notes=notes,
                updated_at=timezone.now(),
            )
            if dry_run:
                created += (0 if r else 1)
                updated += (1 if r else 0)
                continue

            if r:
                for k, v in fields.items():
                    setattr(r, k, v)
                if code and not r.code:
                    r.code = code
                if doc and not r.document_id:
                    r.document_id = doc
                r.full_clean(exclude=None)
                r.save()
                updated += 1
            else:
                r = Reader.objects.create(
                    code=code or None,
                    document_id=doc or None,
                    **fields,
                )
                created += 1

        if dry_run:
            self.stdout.write(self.style.WARNING("DRY-RUN activo. No se realizaron cambios."))
        self.stdout.write(self.style.SUCCESS(f"Lectores procesados: created={created} updated={updated} skipped={skipped}"))
        if dry_run:
            raise SystemExit(0) 
