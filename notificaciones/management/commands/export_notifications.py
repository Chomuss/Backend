from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterable, Optional

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from ...tasks.export import export_notifications_csv


def _parse_when(v: Optional[str], *, end_of_day: bool = False):
    """
    Acepta 'YYYY-MM-DD' o datetime ISO-8601. Si es date y end_of_day=True, fija 23:59:59.
    Devuelve timezone-aware.
    """
    if not v:
        return None
    v = v.strip()
    dt = parse_datetime(v)
    if dt:
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone.get_current_timezone())
        return dt
    d = parse_date(v)
    if not d:
        raise CommandError(f"Fecha/hora inválida: {v}")
    if end_of_day:
        dt = timezone.datetime(d.year, d.month, d.day, 23, 59, 59)
    else:
        dt = timezone.datetime(d.year, d.month, d.day, 0, 0, 0)
    return timezone.make_aware(dt, timezone.get_current_timezone())


class Command(BaseCommand):
    help = "Exporta notificaciones a CSV, filtrando por rango/estado/canal."

    def add_arguments(self, parser):
        parser.add_argument("--from", dest="date_from", default="", help="Fecha o datetime inicial (YYYY-MM-DD o ISO).")
        parser.add_argument("--to", dest="date_to", default="", help="Fecha o datetime final (YYYY-MM-DD o ISO).")
        parser.add_argument("--status", action="append", default=[], help="Puede repetirse: QUEUED|PROCESSING|SENT|FAILED|CANCELLED|RETRY")
        parser.add_argument("--channel", default="", help="EMAIL|SMS|PUSH|WEBHOOK (opcional)")
        parser.add_argument("--output", default="", help="Ruta de salida; si se omite, imprime a stdout.")

    def handle(self, *args, **opts):
        date_from = _parse_when(opts.get("date_from"), end_of_day=False)
        date_to = _parse_when(opts.get("date_to"), end_of_day=True)

        statuses: Optional[Iterable[str]] = None
        raw_statuses = [s.strip().upper() for s in (opts.get("status") or []) if s.strip()]
        if raw_statuses:
            statuses = raw_statuses

        channel = (opts.get("channel") or "").strip().upper() or None

        filename, content = export_notifications_csv(
            date_from=date_from,
            date_to=date_to,
            statuses=statuses,
            channel=channel,
        )

        output = (opts.get("output") or "").strip()
        if output:
            p = Path(output)
            p.write_bytes(content)
            self.stdout.write(self.style.SUCCESS(f"Exportado → {p}"))
        else:
            try:
                sys.stdout.buffer.write(content)
            except Exception:
                sys.stdout.write(content.decode("utf-8"))
