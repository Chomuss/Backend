from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from ...services import commands as cmd


class Command(BaseCommand):
    help = "Importa espacios (rooms) desde CSV o JSON. Soporta campos: code,name,kind,building,floor,capacity,is_active,features,notes"

    def add_arguments(self, parser):
        parser.add_argument("--file", required=True, help="Ruta a CSV/JSON con la definición de espacios")
        parser.add_argument("--update", action="store_true", help="Actualiza si el code ya existe")

    def handle(self, *args, **options):
        file_path = Path(options["file"])
        if not file_path.exists():
            raise CommandError(f"Archivo no encontrado: {file_path}")

        ext = file_path.suffix.lower()
        rows: list[dict[str, Any]] = []
        if ext == ".csv":
            with file_path.open("r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    rows.append(dict(row))
        elif ext in {".json", ".ndjson"}:
            with file_path.open("r", encoding="utf-8") as f:
                if ext == ".json":
                    rows = json.load(f)
                    if not isinstance(rows, list):
                        raise CommandError("JSON debe ser una lista de objetos.")
                else:  # ndjson
                    for line in f:
                        if line.strip():
                            rows.append(json.loads(line))
        else:
            raise CommandError("Extensión no soportada. Usa .csv, .json o .ndjson")

        created = 0
        updated = 0
        failed = 0

        for raw in rows:
            payload = {
                "code": (raw.get("code") or "").strip(),
                "name": (raw.get("name") or "").strip(),
                "kind": (raw.get("kind") or "CLASSROOM").strip() or "CLASSROOM",
                "building": (raw.get("building") or "").strip(),
                "floor": (raw.get("floor") or "").strip(),
                "capacity": int(raw.get("capacity") or 0),
                "is_active": str(raw.get("is_active") or "true").lower() in {"1", "true", "yes", "y", "si", "sí"},
                "notes": (raw.get("notes") or "").strip(),
            }
            features = raw.get("features")
            if isinstance(features, str) and features.strip():
                try:
                    payload["features"] = json.loads(features)
                except Exception:
                    payload["features"] = {"raw": features}
            elif isinstance(features, dict):
                payload["features"] = features

            if not payload["code"] or not payload["name"]:
                self.stderr.write(self.style.WARNING(f"[skip] Falta code/name en fila: {raw}"))
                failed += 1
                continue

            if options["update"]:
                res = cmd.update_space_by_code(code=payload["code"], patch=payload)
            else:
                res = cmd.create_space(**payload)

            if res.ok:
                if options["update"]:
                    updated += 1
                else:
                    created += 1
                self.stdout.write(self.style.SUCCESS(f"[ok] {payload['code']}"))
            else:
                failed += 1
                self.stderr.write(self.style.ERROR(f"[fail] {payload['code']}: {res.detail}"))

        self.stdout.write(self.style.SUCCESS(f"Import finalizado. created={created} updated={updated} failed={failed}"))
