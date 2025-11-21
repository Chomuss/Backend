from __future__ import annotations

from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone

from models.domain import Evaluation, EvaluationGrade, PeriodClosure


# ======================================================
# 1) Recalcular promedio de la evaluación ante cambios de notas
# ======================================================
@receiver(post_save, sender=EvaluationGrade)
@receiver(post_delete, sender=EvaluationGrade)
def recompute_evaluation_average(sender, instance: EvaluationGrade, **kwargs):
    ev: Evaluation = instance.evaluation
    try:
        with transaction.atomic():
            ev.recompute_average_cache()
    except Exception as e:
        print(f"[EVALUACIONES] Error recalculando promedio para {ev}: {e}")


# ======================================================
# 2) Sincronizar lock de evaluaciones cuando el PeriodClosure cambia por admin
# ======================================================
@receiver(post_save, sender=PeriodClosure)
def sync_evaluations_lock_on_closure_change(sender, instance: PeriodClosure, created, **kwargs):
    if created:
        return
    try:
        qs = Evaluation.objects.filter(
            course_subject=instance.course_subject, period=instance.period
        )
        if instance.is_closed:
            qs.update(is_locked=True, updated_at=timezone.now())
        else:
            qs.update(is_locked=False, updated_at=timezone.now())
    except Exception as e:
        print(f"[EVALUACIONES] Error sincronizando locks por cierre {instance.id}: {e}")
