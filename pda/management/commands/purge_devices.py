from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from ...models.domain import Device


class Command(BaseCommand):
    help = (
        "Elimina (soft o hard) dispositivos inactivos u 'huérfanos'. "
        "Por defecto hace soft delete de los que no se ven hace 365 días."
    )

    def add_arguments(self, parser):
        parser.add_argument("--older-than-days", type=int, default=365, help="Inactividad (días) para purgar (por last_seen).")
        parser.add_argument("--orphaned-only", action="store_true", help="Solo dispositivos sin usuario asignado (user_id is NULL).")
        parser.add_argument("--hard", action="store_true", help="Elimina físicamente (hard delete). Por defecto: soft delete.")
        parser.add_argument(
            "--status-in",
            nargs="*",
            default=None,
            help="Filtra por estados (p. ej. ACTIVE RETIRED). Si se omite, no filtra por estado.",
        )

    def handle(self, *args, **opts):
        days = int(opts["older_than_days"])
        orphaned_only = bool(opts["orphaned_only"])
        hard = bool(opts["hard"])
        status_in = opts["status_in"]

        cutoff = timezone.now() - timedelta(days=days)

        qs = Device.objects.filter(is_deleted=False, last_seen__lt=cutoff)
        if orphaned_only:
            qs = qs.filter(user__isnull=True)
        if status_in:
            qs = qs.filter(status__in=[s.upper() for s in status_in])

        count = qs.count()
        if count == 0:
            self.stdout.write(self.style.NOTICE("No hay dispositivos para purgar."))
            return

        if hard:
            qs.delete()
            self.stdout.write(self.style.WARNING(f"Hard delete de {count} dispositivos."))
        else:
            now = timezone.now()
            updated = qs.update(is_deleted=True, deleted_at=now)
            self.stdout.write(self.style.SUCCESS(f"Soft delete de {updated} dispositivos."))
