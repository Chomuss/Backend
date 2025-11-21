from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

import yaml

from ...models.domain import Shortcut

User = get_user_model()


class Command(BaseCommand):
    help = (
        "Carga/actualiza accesos directos (shortcuts) desde un archivo YAML/JSON.\n"
        "Identificador natural: (user_id, label). Si user_id es None crea 'globales'."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            "-f",
            dest="file_path",
            required=True,
            help="Ruta a archivo .yaml/.yml/.json con la definición de shortcuts",
        )
        parser.add_argument(
            "--user-id",
            type=int,
            default=None,
            help="Asignar los shortcuts a un usuario específico (por ID). Si se omite, quedan globales (user=None).",
        )
        parser.add_argument(
            "--clear-existing",
            action="store_true",
            help="Antes de importar, marca como eliminados (soft delete) los atajos existentes del usuario/ámbito.",
        )
        parser.add_argument(
            "--hard-delete",
            action="store_true",
            help="Con --clear-existing, en lugar de soft delete, elimina físicamente (hard delete).",
        )

    def handle(self, *args, **options):
        file_path = options["file_path"]
        user_id = options.get("user_id")
        clear_existing = bool(options.get("clear_existing"))
        hard_delete = bool(options.get("hard_delete"))

        path = Path(file_path)
        if not path.exists():
            raise CommandError(f"Archivo no encontrado: {file_path}")

        user = None
        if user_id is not None:
            user = User.objects.filter(id=user_id).first()
            if not user:
                raise CommandError(f"Usuario id={user_id} no existe.")

        try:
            raw = path.read_text(encoding="utf-8")
            if path.suffix.lower() in (".yaml", ".yml"):
                if not yaml:
                    raise CommandError("PyYAML no está instalado. Use JSON o instale 'pyyaml'.")
                data = yaml.safe_load(raw)
            else:
                data = json.loads(raw)
        except Exception as ex:
            raise CommandError(f"No se pudo parsear el archivo: {ex}") from ex

        items: Iterable[dict[str, Any]]
        if isinstance(data, dict) and "shortcuts" in data:
            items = data["shortcuts"] or []
        elif isinstance(data, list):
            items = data
        else:
            raise CommandError("Estructura inválida. Debe ser lista o {'shortcuts': [...]}")

        if clear_existing:
            qs = Shortcut.objects.all()
            if user is not None:
                qs = qs.filter(user_id=user.id)
            else:
                qs = qs.filter(user__isnull=True)
            if hard_delete:
                deleted_count = qs.count()
                qs.delete()
                self.stdout.write(self.style.WARNING(f"Hard delete de {deleted_count} shortcuts previos."))
            else:
                now = timezone.now()
                updated = qs.update(is_deleted=True, deleted_at=now)
                self.stdout.write(self.style.WARNING(f"Soft delete de {updated} shortcuts previos."))

        created, updated = 0, 0
        for obj in items:
            label = (obj.get("label") or "").strip()
            if not label:
                self.stderr.write(self.style.ERROR("Saltando registro sin 'label'."))
                continue

            defaults = {
                "icon": (obj.get("icon") or "").strip(),
                "url": (obj.get("url") or "").strip(),
                "position": int(obj.get("position") or 0),
                "is_active": bool(obj.get("is_active", True)),
                "visibility": (obj.get("visibility") or "USER").upper(), 
                "updated_at": timezone.now(),
                "is_deleted": False,
                "deleted_at": None,
            }

            lookup = {"label": label, "user": user}
            inst, was_created = Shortcut.objects.update_or_create(defaults=defaults, **lookup)
            created += 1 if was_created else 0
            updated += 0 if was_created else 1

        self.stdout.write(self.style.SUCCESS(f"Shortcuts importados. created={created}, updated={updated}"))
