from __future__ import annotations

from datetime import date, datetime
from django.core.management.base import BaseCommand
from django.utils.dateparse import parse_date

from ...tasks.process import rebuild_daily_stats


class Command(BaseCommand):
    help = "Reconstruye índices/métricas diarias de auditoría (AuditDailyStat) en un rango de fechas."

    def add_arguments(self, parser):
        parser.add_argument("--start", dest="start", help="Fecha inicio (YYYY-MM-DD). Default: hoy-30d")
        parser.add_argument("--end", dest="end", help="Fecha fin (YYYY-MM-DD). Default: hoy")

    def handle(self, *args, **opts):
        d_end = parse_date(opts.get("end")) if opts.get("end") else date.today()
        if not d_end:
            d_end = date.today()
        d_start = parse_date(opts.get("start")) if opts.get("start") else None

        self.stdout.write(f"Reconstruyendo métricas entre {d_start or 'hoy-30d'} y {d_end}…")
        rebuild_daily_stats(date_from=d_start, date_to=d_end)
        self.stdout.write(self.style.SUCCESS("Reconstrucción completada."))
