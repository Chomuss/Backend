from __future__ import annotations

import json
from typing import Any, Dict, List

from django.core.management.base import BaseCommand, CommandError

from ...models.domain import FeatureFlag

class Command(BaseCommand):
    help = "Exporta FeatureFlags a JSON (stdout o archivo)."

    def add_arguments(self, parser):
        parser.add_argument("--env", default=None, help="Filtra por environment (prod|stage|test|dev)")
        parser.add_argument("--include-disabled", action="store_true", help="Incluye flags deshabilitados")
        parser.add_argument("--output", default=None, help="Ruta de archivo para escribir el JSON")
        parser.add_argument("--pretty", action="store_true", help="Indentación legible")

    def handle(self, *args, **opts):
        qs = FeatureFlag.objects.filter(is_deleted=False)
        if opts["env"]:
            qs = qs.filter(environment=opts["env"])
        if not opts["include_disabled"]:
            qs = qs.filter(is_enabled=True)

        data: List[Dict[str, Any]] = []
        for f in qs.order_by("environment", "slug"):
            data.append({
                "slug": f.slug,
                "name": f.name,
                "description": f.description,
                "environment": f.environment,
                "enabled": f.is_enabled,
                "rollout_percentage": f.rollout_percentage,
                "conditions": f.conditions,
                "starts_at": f.starts_at.isoformat() if f.starts_at else None,
                "ends_at": f.ends_at.isoformat() if f.ends_at else None,
                "updated_at": f.updated_at.isoformat() if f.updated_at else None,
            })

        payload = json.dumps(data, ensure_ascii=False, indent=2 if opts["pretty"] else None)
        if opts["output"]:
            try:
                with open(opts["output"], "w", encoding="utf-8") as f:
                    f.write(payload)
                self.stdout.write(self.style.SUCCESS(f"Exportado {len(data)} flags a {opts['output']}"))
            except Exception as e:
                raise CommandError(str(e))
        else:
            self.stdout.write(payload)
