from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from mensajeria.models.domain import OutboxMessage


class Command(BaseCommand):
    help = "Limpia Outbox antiguo por estado. Por defecto borra SENT y FAILED anteriores a --days días."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30, help="Antigüedad mínima en días")
        parser.add_argument(
            "--statuses",
            type=str,
            default="SENT,FAILED",
            help="Estados separados por coma a depurar (ej: SENT,FAILED)",
        )
        parser.add_argument("--dry-run", action="store_true", help="No borra, solo muestra conteo")
        parser.add_argument("--limit", type=int, default=0, help="Máximo a borrar por corrida (0=sin límite)")

    @transaction.atomic
    def handle(self, *args, **opts):
        days = int(opts["days"] or 30)
        statuses = [s.strip().upper() for s in (opts["statuses"] or "SENT,FAILED").split(",") if s.strip()]
        dry_run = bool(opts["dry_run"])
        limit = int(opts["limit"] or 0)

        older_than = timezone.now() - timedelta(days=days)
        qs = OutboxMessage.objects.filter(created_at__lt=older_than, status__in=statuses).order_by("id")
        total = qs.count()

        if dry_run:
            self.stdout.write(self.style.WARNING(f"[DRY-RUN] Candidatos a borrar: {total} (status in {statuses}, > {days}d)"))
            return

        if limit:
            ids = list(qs.values_list("id", flat=True)[:limit])
            deleted, _ = OutboxMessage.objects.filter(id__in=ids).delete()
        else:
            deleted, _ = qs.delete()

        self.stdout.write(self.style.SUCCESS(f"Outbox purgado: {deleted} registros (status in {statuses}, > {days}d)"))
