from __future__ import annotations

import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from models.domain import Item, Location, StockMovement

class Command(BaseCommand):
    help = "Importa stock inicial desde CSV (crea movimientos de entrada)."

    def add_arguments(self, parser):
        parser.add_argument("csv_path", type=str, help="Ruta al CSV")
        parser.add_argument("--delimiter", default=",")
        parser.add_argument("--effective-at", type=str, default=None, help="ISO datetime para los movimientos")
        parser.add_argument("--dry-run", action="store_true")

    @transaction.atomic
    def handle(self, *args, **opts):
        csv_path = Path(opts["csv_path"])
        if not csv_path.exists():
            raise CommandError(f"Archivo no encontrado: {csv_path}")

        delimiter = opts["delimiter"]
        effective_at = opts["effective_at"]
        dry_run = opts["dry_run"]

        if effective_at:
            try:
                when = timezone.datetime.fromisoformat(effective_at)
                if timezone.is_naive(when):
                    when = timezone.make_aware(when, timezone.get_current_timezone())
            except Exception as exc:
                raise CommandError(f"Fecha inválida: {effective_at} ({exc})")
        else:
            when = timezone.now()

        created = 0
        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter=delimiter)
            for i, row in enumerate(reader, start=1):
                sku = (row.get("sku") or "").strip()
                loc_code = (row.get("location_code") or "").strip()
                qty_str = (row.get("quantity") or "").strip()
                if not sku or not loc_code or not qty_str:
                    self.stderr.write(f"[L{i}] Fila inválida (sku/location/quantity).")
                    continue
                try:
                    qty = float(qty_str)
                except Exception:
                    self.stderr.write(f"[L{i}] quantity inválida: {qty_str}")
                    continue

                item = Item.objects.filter(sku=sku, is_active=True).first()
                if not item:
                    self.stderr.write(f"[L{i}] Item no encontrado/activo: {sku}")
                    continue

                location, _ = Location.objects.get_or_create(code=loc_code, defaults={"name": loc_code})

                StockMovement.objects.create(
                    item=item,
                    src_location=None,
                    dst_location=location,
                    quantity=qty,
                    status="CONFIRMED",
                    effective_at=when,
                    reason="INITIAL_IMPORT",
                    metadata={"source": "import_stock"},
                )
                created += 1

        if dry_run:
            self.stdout.write(self.style.WARNING("DRY-RUN: se deshacen cambios."))
            raise CommandError("Dry-run solicitado; rollback intencional.")

        self.stdout.write(self.style.SUCCESS(f"Movimientos creados: {created}"))
