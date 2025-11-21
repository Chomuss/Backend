from __future__ import annotations

from django.core.management.base import BaseCommand
from tasks.process import reconcile_balances, expire_reservations 

class Command(BaseCommand):
    help = "Recalcula balances y expira reservas antiguas."

    def add_arguments(self, parser):
        parser.add_argument("--expire-hours", type=int, default=48, help="Horas para expirar reservas (48 por defecto)")

    def handle(self, *args, **opts):
        stats = {}
        stats["reconcile"] = reconcile_balances()
        stats["expired"] = expire_reservations(max_age_hours=opts["expire_hours"])
        self.stdout.write(self.style.SUCCESS(f"OK: {stats}"))
