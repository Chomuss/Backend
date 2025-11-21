from __future__ import annotations

import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from models.domain import ItemCategory, Item 

class Command(BaseCommand):
    help = "Importa catálogo (categorías e ítems) desde CSV."

    def add_arguments(self, parser):
        parser.add_argument("csv_path", type=str, help="Ruta al CSV")
        parser.add_argument("--delimiter", default=",")
        parser.add_argument("--dry-run", action="store_true")

    @transaction.atomic
    def handle(self, *args, **opts):
        csv_path = Path(opts["csv_path"])
        if not csv_path.exists():
            raise CommandError(f"Archivo no encontrado: {csv_path}")

        delimiter = opts["delimiter"]
        dry_run = opts["dry_run"]
        created_cat = updated_cat = created_item = updated_item = 0

        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter=delimiter)
            for i, row in enumerate(reader, start=1):
                cat_slug = (row.get("category_slug") or "").strip()
                cat_name = (row.get("category_name") or "").strip()
                sku = (row.get("sku") or "").strip()
                name = (row.get("name") or "").strip()
                uom = (row.get("uom") or "UN").strip()
                is_active = (row.get("is_active") or "1").strip() not in {"0", "false", "False", ""}

                if not sku or not name:
                    self.stderr.write(f"[L{i}] Fila inválida (sku/name vacíos).")
                    continue

                category = None
                if cat_slug:
                    category, was_created = ItemCategory.objects.get_or_create(
                        slug=cat_slug, defaults={"name": cat_name or cat_slug}
                    )
                    if was_created:
                        created_cat += 1
                    elif cat_name and category.name != cat_name:
                        category.name = cat_name
                        category.save(update_fields=["name", "updated_at"])
                        updated_cat += 1

                item, was_created = Item.objects.get_or_create(
                    sku=sku,
                    defaults={"name": name, "uom": uom, "category": category, "is_active": is_active},
                )
                if was_created:
                    created_item += 1
                else:
                    changed = False
                    if name and item.name != name:
                        item.name = name; changed = True
                    if uom and item.uom != uom:
                        item.uom = uom; changed = True
                    if (item.category_id or None) != (category.id if category else None):
                        item.category = category; changed = True
                    if item.is_active != is_active:
                        item.is_active = is_active; changed = True
                    if changed:
                        item.save(update_fields=["name", "uom", "category", "is_active", "updated_at"])
                        updated_item += 1

        if dry_run:
            self.stdout.write(self.style.WARNING("DRY-RUN: se deshacen cambios."))
            raise CommandError("Dry-run solicitado; rollback intencional.")

        self.stdout.write(self.style.SUCCESS(
            f"Categorías: +{created_cat}/~{updated_cat} — Items: +{created_item}/~{updated_item}"
        ))
