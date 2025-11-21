from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

from django.core.management.base import BaseCommand, CommandError
from django.utils.dateparse import parse_datetime

from ...tasks import export as xport


def _parse_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    dt = parse_datetime(val)
    if not dt:
        raise CommandError(f"Fecha/hora inválida: {val}. Use ISO-8601, ej: 2025-10-20T10:30:00Z")
    return dt


class Command(BaseCommand):
    help = "Exporta documentos a CSV (archivo local o guardado como StorageAsset)."

    def add_arguments(self, parser):
        parser.add_argument("--from", dest="from_dt", help="Inicio (ISO-8601).", default=None)
        parser.add_argument("--to", dest="to_dt", help="Fin (ISO-8601).", default=None)
        parser.add_argument("--folder", dest="folder_id", type=int, default=None, help="Filtrar por folder_id.")
        parser.add_argument("--to-file", dest="to_file", help="Ruta de salida CSV.")
        parser.add_argument("--as-asset", dest="as_asset", action="store_true", help="Guardar como StorageAsset.")
        parser.add_argument("--tag", dest="tag", default="export", help="Tag del asset (si --as-asset).")

    def handle(self, *args, **opts):
        from_dt = _parse_dt(opts.get("from_dt"))
        to_dt = _parse_dt(opts.get("to_dt"))
        folder = opts.get("folder_id")
        to_file = opts.get("to_file")
        as_asset = bool(opts.get("as_asset"))
        tag = opts.get("tag") or "export"

        if not to_file and not as_asset:
            raise CommandError("Debes indicar --to-file o --as-asset.")

        if to_file:
            cf = xport.export_documents_csv(from_dt=from_dt, to_dt=to_dt, folder_id=folder)
            out = Path(to_file)
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("wb") as f:
                f.write(cf.read())
            self.stdout.write(self.style.SUCCESS(f"OK • CSV exportado a {out}"))
            return

        asset = xport.export_and_store_asset(tag=tag, from_dt=from_dt, to_dt=to_dt, folder_id=folder)
        self.stdout.write(self.style.SUCCESS(f"OK • asset #{asset.id} '{asset.name}'"))
