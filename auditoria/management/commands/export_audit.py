from __future__ import annotations

from django.core.management.base import BaseCommand
from django.utils.dateparse import parse_datetime

from ...tasks.export import export_events_csv


class Command(BaseCommand):
    help = "Exporta eventos de auditoría a CSV (seguro)."

    def add_arguments(self, parser):
        parser.add_argument("--since", help="Datetime ISO (inclusivo).")
        parser.add_argument("--until", help="Datetime ISO (inclusivo).")
        parser.add_argument("--app", help="Filtra por app", default=None)
        parser.add_argument("--outcome", help="Filtra por outcome", default=None)
        parser.add_argument("--out-dir", default="/tmp", help="Directorio de salida (default /tmp)")
        parser.add_argument("--prefix", default="audit_export", help="Prefijo del archivo (default audit_export)")

    def handle(self, *args, **opts):
        since = parse_datetime(opts.get("since")) if opts.get("since") else None
        until = parse_datetime(opts.get("until")) if opts.get("until") else None

        path = export_events_csv(
            since=since,
            until=until,
            app=opts.get("app"),
            outcome=opts.get("outcome"),
            out_dir=opts.get("out_dir") or "/tmp",
            filename_prefix=opts.get("prefix") or "audit_export",
        )
        self.stdout.write(self.style.SUCCESS(f"Export listo: {path}"))
