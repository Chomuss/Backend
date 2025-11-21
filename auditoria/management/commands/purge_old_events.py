from __future__ import annotations

from django.core.management.base import BaseCommand

from ...tasks.process import purge_old_events


class Command(BaseCommand):
    help = "Purga eventos de auditoría antiguos (por política de retención)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=365, help="Retener últimos N días (default 365)")

    def handle(self, *args, **opts):
        keep_days = int(opts["days"])
        self.stdout.write(f"Purga de eventos anteriores a {keep_days} días…")
        n = purge_old_events(keep_days=keep_days)
        self.stdout.write(self.style.SUCCESS(f"Listo. Eliminados: {n}"))
