from __future__ import annotations

from django.core.management.base import BaseCommand
from tasks.export import export_balances_csv

class Command(BaseCommand):
    help = "Exporta snapshot de balances a CSV y lo guarda en default storage."

    def add_arguments(self, parser):
        parser.add_argument("--path-prefix", default="exports/inventario")

    def handle(self, *args, **opts):
        name = export_balances_csv(path_prefix=opts["path_prefix"])
        self.stdout.write(self.style.SUCCESS(f"Export guardado en: {name}"))
