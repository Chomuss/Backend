from __future__ import annotations

import logging
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from ...models.domain import Observation, FollowUp, Action

logger = logging.getLogger(__name__)


def _last_activity_dt(obs: Observation) -> timezone.datetime:
    ts = obs.updated_at
    fu = (
        FollowUp.objects.filter(observation=obs)
        .order_by("-updated_at")
        .values_list("updated_at", flat=True)
        .first()
    )
    ac = (
        Action.objects.filter(observation=obs)
        .order_by("-updated_at")
        .values_list("updated_at", flat=True)
        .first()
    )
    for dt in (fu, ac):
        if dt and dt > ts:
            ts = dt
    return ts


class Command(BaseCommand):
    help = (
        "Cierra observaciones abiertas sin actividad reciente.\n"
        "Reglas:\n"
        "- Estados objetivo: ABIERTA/EN_GESTION\n"
        "- No cierra si hay FollowUps PENDIENTE o Acción no cumplida con due_at futuro.\n"
        "- Se considera ‘estancada’ si sin actividad desde --days días."
    )

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30, help="Inactividad en días (default 30).")
        parser.add_argument("--period", type=int, help="ID de periodo (opcional).")
        parser.add_argument("--student", type=int, help="ID de estudiante (opcional).")
        parser.add_argument("--dry-run", action="store_true", help="Solo informar, no cerrar.")
        parser.add_argument("--verbose", action="store_true", help="Listar cada cierre.")

    def handle(self, *args, **opts):
        days = int(opts["days"])
        period = opts.get("period")
        student = opts.get("student")
        dry = bool(opts["dry_run"])
        verbose = bool(opts["verbose"])

        cutoff = timezone.now() - timedelta(days=days)
        qs = Observation.objects.filter(status__in=["ABIERTA", "EN_GESTION"])
        if period:
            qs = qs.filter(period_id=period)
        if student:
            qs = qs.filter(student_id=student)

        closed = 0
        checked = 0

        self.stdout.write(self.style.MIGRATE_HEADING(f"[OBS/CLOSE] Buscando estancadas (> {days}d sin actividad)…"))

        for obs in qs.iterator():
            checked += 1
            last = _last_activity_dt(obs)
            if last and last > cutoff:
                continue

            has_future_followups = FollowUp.objects.filter(
                observation=obs, status="PENDIENTE", due_at__gte=timezone.now()
            ).exists()
            has_future_actions = Action.objects.filter(
                observation=obs, fulfilled_at__isnull=True, due_at__gte=timezone.now()
            ).exists()
            if has_future_followups or has_future_actions:
                continue

            if verbose:
                self.stdout.write(f"Cerrar OBS#{obs.id} (last={last:%Y-%m-%d %H:%M} ≤ cutoff={cutoff:%Y-%m-%d %H:%M})")

            if not dry:
                with transaction.atomic():
                    obs.status = "CERRADA"
                    obs.save(update_fields=["status", "updated_at"])
                closed += 1

        self.stdout.write(self.style.SUCCESS(f"[OBS/CLOSE] Revisadas={checked} · Cerradas={closed}"))
