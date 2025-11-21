from __future__ import annotations

import csv
from collections import defaultdict
from datetime import datetime, date
from pathlib import Path
from typing import Dict, Tuple

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from ...models.domain import OccupancyLog


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        if len(s) == 10:
            d = datetime.fromisoformat(s)
            return timezone.make_aware(datetime(d.year, d.month, d.day, 0, 0, 0))
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return timezone.make_aware(dt) if timezone.is_naive(dt) else dt
    except Exception:
        return None


class Command(BaseCommand):
    help = "Reconstruye/agrega un reporte agregado de ocupación por espacio y día (solo imprime/exporta; no modifica modelos)."

    def add_arguments(self, parser):
        parser.add_argument("--from", dest="date_from", required=False, help="Fecha/fecha-hora inicio (AAAA-MM-DD o ISO)")
        parser.add_argument("--to", dest="date_to", required=False, help="Fecha/fecha-hora término (AAAA-MM-DD o ISO)")
        parser.add_argument("--space", dest="space", type=int, required=False, help="Filtrar por ID de espacio")
        parser.add_argument("--output", dest="output", required=False, help="Ruta CSV donde guardar el agregado")

    def handle(self, *args, **options):
        dt_from = _parse_dt(options.get("date_from")) or timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
        dt_to = _parse_dt(options.get("date_to")) or timezone.now()
        if dt_to <= dt_from:
            raise CommandError("Rango de fechas inválido.")

        qs = OccupancyLog.objects.select_related("space").filter(start_at__gte=dt_from, end_at__lte=dt_to)
        if options.get("space"):
            qs = qs.filter(space_id=int(options["space"]))

        agg: Dict[Tuple[int, date], dict] = defaultdict(lambda: {"minutes": 0, "peak": 0, "space_code": ""})

        for log in qs:
            key = (log.space_id, log.start_at.date())
            delta = (log.end_at - log.start_at).total_seconds() / 60.0
            row = agg[key]
            row["minutes"] += max(0, int(delta))
            row["peak"] = max(row["peak"], int(log.measured_count or 0))
            row["space_code"] = getattr(log.space, "code", "")

        if options.get("output"):
            path = Path(options["output"])
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["space_id", "space_code", "date", "minutes", "peak"])
                for (space_id, d), row in sorted(agg.items(), key=lambda x: (x[0][0], x[0][1])):
                    w.writerow([space_id, row["space_code"], d.isoformat(), row["minutes"], row["peak"]])
            self.stdout.write(self.style.SUCCESS(f"Agregado exportado a {path}"))
        else:
            for (space_id, d), row in sorted(agg.items(), key=lambda x: (x[0][0], x[0][1])):
                self.stdout.write(f"{space_id} {row['space_code']} {d}: {row['minutes']} minutos, pico={row['peak']}")

        self.stdout.write(self.style.SUCCESS(f"Procesado {len(agg)} filas agregadas en rango {dt_from} → {dt_to}"))
