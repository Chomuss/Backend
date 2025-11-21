from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction
from django.utils import timezone

from ...models.domain import (
    Author,
    Publisher,
    CategoryTag,
    Book,
    BookCopy,
)
from ...services import commands as cmd


def _split_multi(val: str | None) -> list[str]:
    if not val:
        return []
    raw = val.replace(";", "|").replace(",", "|")
    return [x.strip() for x in raw.split("|") if x.strip()]


def _read_rows(path: Path, *, encoding: str, delimiter: str) -> Iterable[dict]:
    if path.suffix.lower() in {".csv", ".txt"}:
        with path.open("r", encoding=encoding, newline="") as fh:
            reader = csv.DictReader(fh, delimiter=delimiter)
            for row in reader:
                yield row
    else:
        raise SystemExit(f"Formato no soportado: {path.suffix}. Usa CSV.")


def _ensure_ok(res: cmd.CommandResult):
    if not res.ok:
        raise ValueError(res.detail or "Operación no permitida.")
    return res.data


def _ensure_publisher(name: str | None) -> Publisher | None:
    if not name:
        return None
    pub, _ = Publisher.objects.get_or_create(name=name.strip()[:120])
    return pub


def _ensure_authors(author_names: list[str]) -> list[Author]:
    out: list[Author] = []
    for n in author_names:
        if not n:
            continue
        a, _ = Author.objects.get_or_create(display_name=n[:140])
        out.append(a)
    return out


def _ensure_categories(categories: list[str]) -> list[CategoryTag]:
    out: list[CategoryTag] = []
    for raw in categories:
        if not raw:
            continue
        slug = raw.strip().lower().replace(" ", "-")[:64]
        name = raw.strip()[:64]
        ct, _ = CategoryTag.objects.get_or_create(slug=slug, defaults={"name": name})
        if not ct.name:
            ct.name = name
            ct.save(update_fields=["name"])
        out.append(ct)
    return out


def _ensure_copies(book: Book, target_count: int, *, dry_run: bool) -> int:
    current = BookCopy.objects.filter(book=book).count()
    needed = max(0, target_count - current)
    if needed == 0:
        return 0
    if dry_run:
        return needed

    created = 0
    next_idx = (BookCopy.objects.filter(book=book).count() or 0) + 1
    for _ in range(needed):
        barcode = f"BK{book.id:06d}-{next_idx:04d}"
        next_idx += 1
        BookCopy.objects.create(book=book, barcode=barcode, status="AVAILABLE")
        created += 1
    Book.objects.filter(id=book.id).update(
        copies_total_cache=BookCopy.objects.filter(book=book).count(),
        copies_available_cache=BookCopy.objects.filter(book=book, status="AVAILABLE").count(),
        updated_at=timezone.now(),
    )
    return created


class Command(BaseCommand):
    help = (
        "Importa/actualiza catálogo de libros por CSV (upsert por ISBN13). "
        "Columnas sugeridas: isbn13,title,subtitle,publisher,published_year,authors,categories,cover_url,copies,notes"
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("path", type=str, help="Ruta al CSV.")
        parser.add_argument("--delimiter", default=",", help="Delimitador CSV (por defecto ',').")
        parser.add_argument("--encoding", default="utf-8", help="Encoding del archivo (utf-8 por defecto).")
        parser.add_argument("--update-only", action="store_true", help="No crear libros nuevos, solo actualizar existentes.")
        parser.add_argument("--create-copies", action="store_true", help="Crear copias si 'copies' > existentes.")
        parser.add_argument("--dry-run", action="store_true", help="No escribe cambios, solo simula e informa.")

    @transaction.atomic
    def handle(self, *args, **opts):
        path = Path(opts["path"])
        if not path.exists():
            raise SystemExit(f"Archivo no encontrado: {path}")

        delimiter = str(opts["delimiter"])
        encoding = str(opts["encoding"])
        update_only = bool(opts["update_only"])
        create_copies = bool(opts["create_copies"])
        dry_run = bool(opts["dry_run"])

        created = updated = skipped = copies_created = 0

        for row in _read_rows(path, encoding=encoding, delimiter=delimiter):
            isbn = (row.get("isbn13") or "").strip()
            title = (row.get("title") or "").strip()
            if not isbn or not title:
                skipped += 1
                continue

            subtitle = (row.get("subtitle") or "").strip() or ""
            publisher_name = (row.get("publisher") or "").strip() or None
            published_year = None
            try:
                if row.get("published_year"):
                    published_year = int(row["published_year"])
            except Exception:
                pass

            authors = _ensure_authors(_split_multi(row.get("authors")))
            categories = _ensure_categories(_split_multi(row.get("categories")))
            cover_url = (row.get("cover_url") or "").strip() or ""
            notes = (row.get("notes") or "").strip() or ""

            book = Book.objects.filter(isbn13=isbn).first()
            if not book and update_only:
                skipped += 1
                continue

            payload = dict(
                isbn13=isbn, title=title, subtitle=subtitle,
                publisher_id=_ensure_publisher(publisher_name).id if publisher_name else None,
                published_year=published_year, cover_url=cover_url, notes=notes,
                author_ids=[a.id for a in authors], category_ids=[c.id for c in categories],
            )

            if dry_run:
                if book:
                    updated += 1
                else:
                    created += 1
                if create_copies:
                    try:
                        target_copies = int(row.get("copies") or 0)
                    except Exception:
                        target_copies = 0
                    if target_copies > 0:
                        copies_created += max(0, target_copies - (book.copies_total_cache if book else 0))
                continue

            res = cmd.upsert_book(**payload)
            book = _ensure_ok(res)
            if res.created:
                created += 1
            else:
                updated += 1

            if create_copies:
                try:
                    target_copies = int(row.get("copies") or 0)
                except Exception:
                    target_copies = 0
                if target_copies > 0:
                    copies_created += _ensure_copies(book, target_copies, dry_run=False)

        if dry_run:
            self.stdout.write(self.style.WARNING("DRY-RUN activo. No se realizaron cambios."))
        self.stdout.write(
            self.style.SUCCESS(
                f"Catálogo procesado: created={created} updated={updated} skipped={skipped} copies_created={copies_created}"
            )
        )
        if dry_run:
            raise transaction.TransactionManagementError("Dry-run: rollback intencional")
