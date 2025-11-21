from __future__ import annotations

import mimetypes
from typing import Optional

from django.db import transaction
from django.db.models import Count, Q
from django.db.models.signals import post_save, post_delete, m2m_changed, pre_save
from django.dispatch import receiver
from django.utils import timezone

from ..models.domain import (
    Observation,
    ObservationAttachment,
    FollowUp,
    Action,
    RiskSnapshot,
)


# ======================================================
# Utilidades internas
# ======================================================
def _now():
    return timezone.now()


def _severity_score(sev: str) -> int:
    """
    Ponderador simple por severidad:
    BAJA=20, MEDIA=45, ALTA=70, CRITICA=90
    """
    sev = (sev or "").upper()
    if sev == "CRITICA":
        return 90
    if sev == "ALTA":
        return 70
    if sev == "MEDIA":
        return 45
    # BAJA u otra
    return 20


def _risk_level(score: int) -> str:
    if score < 33:
        return "BAJO"
    if score < 66:
        return "MEDIO"
    return "ALTO"


def recompute_risk_snapshot(student_id: int, period_id: int | None) -> Optional[RiskSnapshot]:
    """
    Recalcula un score sencillo a partir de observaciones abiertas y seguimientos vencidos.
    Evita depender de otras apps para mantener cohesión.
    """
    if not student_id or not period_id:
        return None

    qs = Observation.objects.filter(student_id=student_id, period_id=period_id)
    if not qs.exists():
        RiskSnapshot.objects.filter(student_id=student_id, period_id=period_id).delete()
        return None

    open_qs = qs.filter(status__in=["ABIERTA", "EN_GESTION"])
    max_sev_score = 0
    for sev in open_qs.values_list("severity", flat=True):
        max_sev_score = max(max_sev_score, _severity_score(sev))

    overdue_count = FollowUp.objects.filter(
        observation__student_id=student_id,
        observation__period_id=period_id,
        status="PENDIENTE",
        due_at__lt=_now(),
    ).count()

    score = max_sev_score + min(10 * overdue_count, 30)
    score = max(0, min(score, 100))
    level = _risk_level(score)

    snap, _ = RiskSnapshot.objects.get_or_create(student_id=student_id, period_id=period_id)
    snap.score = score
    snap.level = level
    snap.source = "MIXTO"
    snap.updated_at = _now()
    snap.save(update_fields=["score", "level", "source", "updated_at"])
    return snap


@receiver(post_delete, sender=Observation)
def cleanup_after_observation_delete(sender, instance: Observation, **kwargs):
    if instance.student_id and instance.period_id:
        recompute_risk_snapshot(instance.student_id, instance.period_id)


# ======================================================
# Attachments: metadata de archivo
# ======================================================
@receiver(pre_save, sender=ObservationAttachment)
def fill_attachment_metadata(sender, instance: ObservationAttachment, **kwargs):
    try:
        if instance.file and hasattr(instance.file, "size") and instance.size in (None, 0):
            instance.size = int(instance.file.size or 0)
    except Exception:
        pass
    try:
        if instance.file and not instance.content_type:
            ctype, _ = mimetypes.guess_type(getattr(instance.file, "name", ""))
            if ctype:
                instance.content_type = ctype
    except Exception:
        pass


@receiver(post_delete, sender=ObservationAttachment)
def touch_observation_on_attachment_delete(sender, instance: ObservationAttachment, **kwargs):
    try:
        instance.observation.save(update_fields=["updated_at"])
    except Exception:
        pass


# ======================================================
# FollowUps: timestamps y riesgo
# ======================================================
@receiver(post_save, sender=FollowUp)
def ensure_followup_consistency(sender, instance: FollowUp, created, **kwargs):
    """
    - Si status=CUMPLIDO y no hay completed_at → set now()
    - Si status!=CUMPLIDO y completed_at tiene valor → limpiarlo
    - Actualiza riesgo
    """
    try:
        changed = False
        if instance.status == "CUMPLIDO" and not instance.completed_at:
            instance.completed_at = _now()
            changed = True
        if instance.status != "CUMPLIDO" and instance.completed_at:
            instance.completed_at = None
            changed = True
        if changed:
            instance.save(update_fields=["completed_at", "updated_at"])
    except Exception:
        pass

    try:
        obs = instance.observation
        if obs.student_id and obs.period_id:
            recompute_risk_snapshot(obs.student_id, obs.period_id)
    except Exception:
        pass


@receiver(post_delete, sender=FollowUp)
def recompute_risk_on_followup_delete(sender, instance: FollowUp, **kwargs):
    try:
        obs = instance.observation
        if obs.student_id and obs.period_id:
            recompute_risk_snapshot(obs.student_id, obs.period_id)
    except Exception:
        pass


# ======================================================
# Actions: coherencia fulfilled/compliance
# ======================================================
@receiver(post_save, sender=Action)
def ensure_action_consistency(sender, instance: Action, created, **kwargs):
    """
    - Si compliance != NO_APLICA y no hay fulfilled_at → set now()
    - Si compliance == NO_APLICA → fulfilled_at debe ser None
    """
    try:
        changed = False
        if instance.compliance != "NO_APLICA" and not instance.fulfilled_at:
            instance.fulfilled_at = _now()
            changed = True
        if instance.compliance == "NO_APLICA" and instance.fulfilled_at:
            instance.fulfilled_at = None
            changed = True
        if changed:
            instance.save(update_fields=["fulfilled_at", "updated_at"])
    except Exception:
        pass

    try:
        obs = instance.observation
        if obs.student_id and obs.period_id:
            recompute_risk_snapshot(obs.student_id, obs.period_id)
    except Exception:
        pass
