from __future__ import annotations

import csv
import json
from pathlib import Path

from django.core.management.base import BaseCommand

from ...models.domain import Device


FIELDS = [
    "id",
    "user_id",
    "platform",
    "device_uid",
    "name",
    "brand",
    "model",
    "os_version",
    "app_version",
    "app_build",
    "status",
    "last_ip",
    "last_seen",
    "created_at",
    "updated_at",
]


class Command(BaseCommand):
    help = "Exporta dispositivos a CSV o JSON. Por defecto, CSV."

    def add_arguments(self, parser):
        parser.add_argument("--out", "-o", required=True, help="Ruta de salida (p. ej. /tmp/devices.csv o .json)")
        parser.add_argument("--format", "-F", choices=["csv", "json"], default="csv", help="Formato de salida")
        parser.add_argument("--include-deleted", action="store_true", help="Incluir dispositivos con is_deleted=True")

    def handle(self, *args, **opts):
        out_path = Path(opts["out"])
        out_fmt = opts["format"]
        include_deleted = bool(opts["include_deleted"])

        qs = Device.objects.all()
        if not include_deleted:
            qs = qs.filter(is_deleted=False)

        out_path.parent.mkdir(parents=True, exist_ok=True)

        if out_fmt == "csv":
            with out_path.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(FIELDS)
                for d in qs.iterator():
                    row = [
                        d.id,
                        d.user_id,
                        d.platform,
                        d.device_uid,
                        d.name,
                        d.brand,
                        d.model,
                        d.os_version,
                        d.app_version,
                        d.app_build,
                        d.status,
                        d.last_ip,
                        (d.last_seen.isoformat() if d.last_seen else ""),
                        (d.created_at.isoformat() if d.created_at else ""),
                        (d.updated_at.isoformat() if d.updated_at else ""),
                    ]
                    w.writerow(row)
        else:
            data = []
            for d in qs.iterator():
                data.append(
                    {
                        "id": d.id,
                        "user_id": d.user_id,
                        "platform": d.platform,
                        "device_uid": d.device_uid,
                        "name": d.name,
                        "brand": d.brand,
                        "model": d.model,
                        "os_version": d.os_version,
                        "app_version": d.app_version,
                        "app_build": d.app_build,
                        "status": d.status,
                        "last_ip": d.last_ip,
                        "last_seen": (d.last_seen.isoformat() if d.last_seen else None),
                        "created_at": (d.created_at.isoformat() if d.created_at else None),
                        "updated_at": (d.updated_at.isoformat() if d.updated_at else None),
                    }
                )
            out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

        self.stdout.write(self.style.SUCCESS(f"Exportación OK → {out_path}"))
