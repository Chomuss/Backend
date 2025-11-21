from __future__ import annotations

from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from ...tasks.export import export_bookings_csv


def _parse_iso(s: str) -> datetime:
    try:
        if len(s) == 10:
            return datetime.fromisoformat(s)
        return datetime.fromisoformat(s)
    except Exception:
        raise CommandError(f"Fecha inválida: {s}")


class Command(BaseCommand):
    help = "Exporta reservas a CSV (rango por start_at)."

    def add_arguments(self, parser):
        parser.add_argument("--from", dest="date_from", required=True, help="Inicio (AAAA-MM-DD o ISO)")
        parser.add_argument("--to", dest="date_to", required=True, help="Término (AAAA-MM-DD o ISO)")
        parser.add_argument("--space", dest="space", type=int, required=False, help="Filtrar por ID de espacio")
        parser.add_argument("--output", dest="output", required=False, help="Ruta donde guardar el CSV (storage por defecto)")

    def handle(self, *args, **options):
        dt_from = _parse_iso(options["date_from"])
        dt_to = _parse_iso(options["date_to"])
        if dt_to <= dt_from:
            raise CommandError("Rango de fechas inválido.")

        out = export_bookings_csv(
            date_from=dt_from,
            date_to=dt_to,
            space_id=options.get("space"),
            to_path=options.get("output"),
        )

        if not out.get("ok"):
            raise CommandError(out.get("detail") or "Error al exportar reservas.")

        if options.get("output"):
            self.stdout.write(self.style.SUCCESS(f"Exportado a {out['path']} (rows={out['count']})"))
        else:
            file_path = Path("bookings.csv")
            file_path.write_bytes(out["content"])
            self.stdout.write(self.style.SUCCESS(f"Exportado localmente: {file_path.resolve()} (rows={out['count']})"))
