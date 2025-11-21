from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from ...models.domain import FeedItem, FeedRead


class Command(BaseCommand):
    help = (
        "Reindexa/regenera el feed histórico:\n"
        "- Marca como eliminados (soft) los items vencidos, salvo que estén fijados por algún usuario.\n"
        "- Elimina lecturas huérfanas (FeedRead que apuntan a feeds inexistentes).\n"
        "- Deduplica lecturas duplicadas por (user, feed_item)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--expire-past-days",
            type=int,
            default=90,
            help="Expira (soft delete) feeds con 'ends_at' anterior a hoy-N, salvo fijados.",
        )
        parser.add_argument("--dry-run", action="store_true", help="Solo mostrar resultados; no aplicar cambios.")

    def handle(self, *args, **opts):
        expire_days = int(opts["expire_past_days"])
        dry_run = bool(opts["dry_run"])
        now = timezone.now()

        cutoff = now - timedelta(days=expire_days)
        pinned_ids = set(
            FeedRead.objects.filter(pinned=True).values_list("feed_item_id", flat=True)
        )
        expired_qs = FeedItem.objects.filter(is_deleted=False, ends_at__lt=cutoff).exclude(id__in=pinned_ids)
        exp_count = expired_qs.count()

        orphan_reads = FeedRead.objects.filter(~Q(feed_item_id__in=FeedItem.objects.values("id")))
        orphan_count = orphan_reads.count()

        dups = (
            FeedRead.objects.values("user_id", "feed_item_id")
            .annotate(c=Count("id"))
            .filter(c__gt=1)
        )
        dup_groups = list(dups)

        if dry_run:
            self.stdout.write(self.style.NOTICE(f"[DRY-RUN] Items a expirar (soft): {exp_count}"))
            self.stdout.write(self.style.NOTICE(f"[DRY-RUN] Lecturas huérfanas: {orphan_count}"))
            self.stdout.write(self.style.NOTICE(f"[DRY-RUN] Grupos duplicados de lecturas: {len(dup_groups)}"))
            return

        with transaction.atomic():
            exp_updated = expired_qs.update(is_deleted=True, deleted_at=now)

            orphans_deleted = orphan_reads.delete()[0] if orphan_count else 0

            total_dups_removed = 0
            for g in dup_groups:
                pairs = (
                    FeedRead.objects.filter(user_id=g["user_id"], feed_item_id=g["feed_item_id"])
                    .order_by("-updated_at", "-id")
                )
                keep = pairs.first()
                removed = pairs.exclude(id=keep.id).delete()[0]
                total_dups_removed += removed

        self.stdout.write(self.style.SUCCESS(f"Items expirados (soft): {exp_updated} de {exp_count}"))
        self.stdout.write(self.style.SUCCESS(f"Lecturas huérfanas eliminadas: {orphans_deleted}"))
        self.stdout.write(self.style.SUCCESS(f"Lecturas duplicadas eliminadas: {total_dups_removed}"))
