from __future__ import annotations

from django.core.management.base import BaseCommand, CommandParser

from ...tasks.export import export_loans_csv


class Command(BaseCommand):
    help = "Exporta préstamos a CSV (opcionalmente por rango de fechas). Guarda el archivo en MEDIA_ROOT/biblioteca_exports o BIBLIO_EXPORT_DIR."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--from", dest="date_from", help="Fecha inicial (YYYY-MM-DD).")
        parser.add_argument("--to", dest="date_to", help="Fecha final (YYYY-MM-DD).")

    def handle(self, *args, **opts):
        path = export_loans_csv(date_from=opts.get("date_from"), date_to=opts.get("date_to"))
        self.stdout.write(self.style.SUCCESS(f"Export listo: {path}"))
