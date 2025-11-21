from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Optional

from django.db import transaction
from django.utils import timezone

from ..models.domain import (
    Observation,
    ObservationAttachment,
    ObservationTag,
    FollowUp,
    Action,
    Referral,
    RiskSnapshot,
)
from .validators import (
    ValidationCtx,
    validate_action_payload,
    validate_attachment,
    validate_followup_payload,
    validate_observation_payload,
    validate_status_transition,
    validate_visibility_transition,
)


# ======================================================
# Resultado estándar
# ======================================================
@dataclass
class CommandResult:
    ok: bool
    id: Optional[int] = None
    detail: str = ""
    data: Any = None
    errors: Any = None


# ======================================================
# Observaciones
# ======================================================
@transaction.atomic
def create_observation(
    *,
    student_id: int,
    period_id: Optional[int],
    course_id: Optional[int],
    title: str,
    summary: str,
    type: str = "ACADEMICA",
    severity: str = "BAJA",
    status: str = "ABIERTA",
    visibility_scope: str = "EQUIPO_CURSO",
    consent_status: str = "NO_APLICA",
    sensitive: bool = False,
    shared_with_guardians: bool = False,
    occurred_at=None,
    author=None,
    coauthor=None,
    assigned_to=None,
    tag_slugs: Iterable[str] = (),
    details: dict | None = None,
) -> CommandResult:
    occurred_at = occurred_at or timezone.now()

    try:
        validate_observation_payload(
            type=type,
            status=status,
            severity=severity,
            title=title,
            summary=summary,
            visibility_scope=visibility_scope,
            consent_status=consent_status,
            sensitive=sensitive,
            shared_with_guardians=shared_with_guardians,
            occurred_at=occurred_at,
        )
        obs = Observation.objects.create(
            student_id=student_id,
            period_id=period_id,
            course_id=course_id,
            author=author,
            coauthor=coauthor,
            assigned_to=assigned_to,
            type=type,
            status=status,
            severity=severity,
            title=title.strip(),
            summary=summary.strip(),
            occurred_at=occurred_at,
            sensitive=sensitive,
            visibility_scope=visibility_scope,
            consent_status=consent_status,
            shared_with_guardians=shared_with_guardians,
            details=details or {},
        )
        if tag_slugs:
            tags = list(ObservationTag.objects.filter(slug__in=list(tag_slugs)))
            if tags:
                obs.tags.add(*tags)

        return CommandResult(ok=True, id=obs.id, data=obs)
    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))


@transaction.atomic
def update_observation(
    *,
    observation_id: int,
    actor,
    patch: dict,
) -> CommandResult:
    """
    patch admite: title, summary, type, severity, status, visibility_scope, consent_status,
    sensitive, shared_with_guardians, occurred_at, assigned_to_id, tag_slugs (lista)
    """
    try:
        obs = Observation.objects.select_for_update().get(pk=observation_id)

        if "visibility_scope" in patch:
            validate_visibility_transition(
                current_scope=obs.visibility_scope,
                new_scope=patch["visibility_scope"],
                ctx=ValidationCtx(actor_is_staff=getattr(actor, "is_staff", False), actor_id=getattr(actor, "id", None)),
            )

        if "status" in patch:
            validate_status_transition(current=obs.status, new=patch["status"])

        validate_observation_payload(
            type=patch.get("type", obs.type),
            status=patch.get("status", obs.status),
            severity=patch.get("severity", obs.severity),
            title=patch.get("title", obs.title),
            summary=patch.get("summary", obs.summary),
            visibility_scope=patch.get("visibility_scope", obs.visibility_scope),
            consent_status=patch.get("consent_status", obs.consent_status),
            sensitive=patch.get("sensitive", obs.sensitive),
            shared_with_guardians=patch.get("shared_with_guardians", obs.shared_with_guardians),
            occurred_at=patch.get("occurred_at", obs.occurred_at),
        )

        for field in (
            "title",
            "summary",
            "type",
            "severity",
            "status",
            "visibility_scope",
            "consent_status",
            "sensitive",
            "shared_with_guardians",
            "occurred_at",
        ):
            if field in patch:
                setattr(obs, field, patch[field])

        if "assigned_to_id" in patch:
            obs.assigned_to_id = patch["assigned_to_id"]

        obs.save()

        if "tag_slugs" in patch:
            slugs = list(patch.get("tag_slugs") or [])
            tags = list(ObservationTag.objects.filter(slug__in=slugs))
            obs.tags.set(tags)

        return CommandResult(ok=True, id=obs.id, data=obs)

    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))


@transaction.atomic
def share_observation_to_guardians(*, observation_id: int, actor, reason: str = "", notes: str = "") -> CommandResult:
    try:
        obs = Observation.objects.select_for_update().get(pk=observation_id)
        obs.share_to_guardians(actor=actor, reason=reason, notes=notes)
        return CommandResult(ok=True, id=obs.id, data=obs)
    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))


@transaction.atomic
def reassign_observation(*, observation_id: int, to_user_id: Optional[int]) -> CommandResult:
    try:
        obs = Observation.objects.select_for_update().get(pk=observation_id)
        obs.assigned_to_id = to_user_id
        obs.save(update_fields=["assigned_to", "updated_at"])
        return CommandResult(ok=True, id=obs.id, data=obs)
    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))


@transaction.atomic
def close_observation(*, observation_id: int, force: bool = False) -> CommandResult:
    try:
        obs = Observation.objects.select_for_update().get(pk=observation_id)
        obs.close(force=force)
        return CommandResult(ok=True, id=obs.id, data=obs)
    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))


@transaction.atomic
def reopen_observation(*, observation_id: int, to_status: str = "EN_GESTION") -> CommandResult:
    try:
        obs = Observation.objects.select_for_update().get(pk=observation_id)
        obs.reopen(to_status=to_status)
        return CommandResult(ok=True, id=obs.id, data=obs)
    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))


# ======================================================
# Adjuntos
# ======================================================
@transaction.atomic
def add_attachment(
    *,
    observation_id: int,
    file,
    uploaded_by,
    title: str = "",
) -> CommandResult:
    try:
        validate_attachment(file)
        att = ObservationAttachment.objects.create(
            observation_id=observation_id,
            title=title or "",
            file=file,
            uploaded_by=uploaded_by,
        )
        return CommandResult(ok=True, id=att.id, data=att)
    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))


# ======================================================
# FollowUps
# ======================================================
@transaction.atomic
def add_followup(
    *,
    observation_id: int,
    title: str,
    notes: str = "",
    due_at=None,
    responsible_id: Optional[int] = None,
) -> CommandResult:
    try:
        validate_followup_payload(title=title, status="PENDIENTE", due_at=due_at, completed_at=None)
        fup = FollowUp.objects.create(
            observation_id=observation_id,
            title=title.strip(),
            notes=(notes or "").strip(),
            due_at=due_at,
            status="PENDIENTE",
            responsible_id=responsible_id,
        )
        return CommandResult(ok=True, id=fup.id, data=fup)
    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))


@transaction.atomic
def complete_followup(*, followup_id: int) -> CommandResult:
    try:
        fup = FollowUp.objects.select_for_update().get(pk=followup_id)
        fup.mark_done()
        return CommandResult(ok=True, id=fup.id, data=fup)
    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))


# ======================================================
# Actions
# ======================================================
@transaction.atomic
def add_action(
    *,
    observation_id: int,
    type: str,
    description: str = "",
    responsible_id: Optional[int] = None,
    due_at=None,
) -> CommandResult:
    try:
        validate_action_payload(type=type, compliance="NO_APLICA", due_at=due_at, fulfilled_at=None)
        act = Action.objects.create(
            observation_id=observation_id,
            type=type,
            description=(description or "").strip(),
            responsible_id=responsible_id,
            due_at=due_at,
            compliance="NO_APLICA",
            fulfilled_at=None,
        )
        return CommandResult(ok=True, id=act.id, data=act)
    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))


@transaction.atomic
def fulfill_action(*, action_id: int, compliance: str = "TOTAL") -> CommandResult:
    try:
        act = Action.objects.select_for_update().get(pk=action_id)
        validate_action_payload(type=act.type, compliance=compliance, due_at=act.due_at, fulfilled_at=timezone.now())
        act.mark_fulfilled(compliance=compliance)
        return CommandResult(ok=True, id=act.id, data=act)
    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))


# ======================================================
# Derivaciones
# ======================================================
@transaction.atomic
def create_referral(
    *,
    observation_id: int,
    type: str,
    target_ct_id: Optional[int] = None,
    target_id: Optional[int] = None,
    notes: str = "",
) -> CommandResult:
    try:
        ref = Referral.objects.create(
            observation_id=observation_id,
            type=type,
            target_ct_id=target_ct_id,
            target_id=target_id,
            notes=(notes or "").strip(),
        )
        return CommandResult(ok=True, id=ref.id, data=ref)
    except Exception as e:
        transaction.set_rollback(True)
        return CommandResult(ok=False, detail=str(e))

