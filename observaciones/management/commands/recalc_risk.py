from __future__ import annotations

import logging

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from models.domain import Observation, FollowUp, Action, RiskSnapshot

logger = logging.getLogger(__name__)


def _score_for_student_period(student_id: int, period_id: int | None) -> tuple[int, str]:
    """
    Cálculo simple basado SOLO en observaciones locales (sin depender de otras apps).
    Heurística:
      - Observación abierta: +8 (BAJA), +14 (MEDIA), +22 (ALTA), +28 (CRITICA)
      - Compartida con apoderados: +6
      - FollowUp vencido: +6 c/u (máx 24)
      - Acción vencida: +6 c/u (máx 24)
    Corte de nivel: 0–33 BAJO, 34–66 MEDIO, 67–100 ALTO.
    """
    obs_q = Observation.objects.filter(student_id=student_id)
    if period_id:
        obs_q = obs_q.filter(period_id=period_id)

    open_obs = obs_q.exclude(status="CERRADA").only("severity", "shared_with_guardians")

    base = 0
    for o in open_obs:
        sev = (o.severity or "BAJA").upper()
        base += 8 if sev == "BAJA" else 14 if sev == "MEDIA" else 22 if sev == "ALTA" else 28
        if o.shared_with_guardians:
            base += 6

    # Vencidos
    now = timezone.now()
    fup_overdue = FollowUp.objects.filter(
        observation__in=obs_q.values_list("id", flat=True),
        status="PENDIENTE",
        due_at__lt=now,
    ).count()
    act_overdue = Action.objects.filter(
        observation__in=obs_q.values_list("id", flat=True),
        fulfilled_at__isnull=True,
        due_at__lt=now,
    ).count()

    base += min(24, fup_overdue * 6)
    base += min(24, act_overdue * 6)

    score = max(0, min(100, base))
    level = "BAJO" if score <= 33 else "MEDIO" if score <= 66 else "ALTO"
    return score, level


class Command(BaseCommand):
    help = "Recalcula RiskSnapshot (score y nivel) por alumno/período basado en observaciones locales."

    def add_arguments(self, parser):
        parser.add_argument("--period", type=int, help="ID del periodo (si no, todos).")
        parser.add_argument("--student", type=int, help="ID del estudiante (si no, todos).")
        parser.add_argument("--dry-run", action="store_true", help="No guardar cambios.")
        parser.add_argument("--reset", action="store_true", help="Eliminar snapshots del filtro antes de recalcular.")

    def handle(self, *args, **opts):
        period = opts.get("period")
        student = opts.get("student")
        dry = bool(opts["dry_run"])
        reset = bool(opts["reset"])

        base = Observation.objects.all()
        if student:
            base = base.filter(student_id=student)
        if period:
            base = base.filter(period_id=period)

        pairs = base.values_list("student_id", "period_id").distinct()
        total = pairs.count()
        self.stdout.write(self.style.MIGRATE_HEADING(f"[OBS/RISK] Recalculando {total} par(es) alumno/periodo…"))

        if reset and not dry:
            rs_qs = RiskSnapshot.objects.all()
            if student:
                rs_qs = rs_qs.filter(student_id=student)
            if period:
                rs_qs = rs_qs.filter(period_id=period)
            deleted, _ = rs_qs.delete()
            self.stdout.write(self.style.WARNING(f"[OBS/RISK] Eliminados {deleted} snapshot(s) previos."))

        upserted = 0
        with transaction.atomic():
            for sid, pid in pairs.iterator():
                score, level = _score_for_student_period(sid, pid)
                if dry:
                    self.stdout.write(f"student={sid} period={pid} -> score={score} level={level}")
                    continue
                obj, _ = RiskSnapshot.objects.get_or_create(student_id=sid, period_id=pid)
                obj.score = score
                obj.level = level
                obj.updated_at = timezone.now()
                obj.save(update_fields=["score", "level", "updated_at"])
                upserted += 1

        self.stdout.write(self.style.SUCCESS(f"[OBS/RISK] Listo. upserted={upserted}"))
