from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.utils import timezone

from ..models.domain import (
    ACTION_TYPES,
    COMPLIANCE_VALUES,
    CONSENT_STATUSES,
    FOLLOWUP_STATUSES,
    OBSERVATION_STATUSES,
    OBSERVATION_TYPES,
    SEVERITY_LEVELS,
    VISIBILITY_SCOPES,
)


# ======================================================
# Config por defecto
# ======================================================
DEFAULT_MAX_ATTACHMENT_MB = 10
DEFAULT_ALLOWED_MIME_PREFIXES = (
    "image/", "application/pdf", "text/plain",
)


@dataclass(frozen=True)
class ValidationCtx:
    actor_is_staff: bool = False
    actor_id: Optional[int] = None


# ======================================================
# Helpers
# ======================================================
def _is_blank(s: Optional[str]) -> bool:
    return not (s or "").strip()


def _sanitize_text(s: str, *, max_len: int = 4000) -> str:
    s = (s or "").strip()
    s = re.sub(r"\s+", " ", s)
    return s[:max_len]


# ======================================================
# Validaciones de Observación
# ======================================================
def validate_observation_payload(
    *,
    type: str,
    status: str,
    severity: str,
    title: str,
    summary: str,
    visibility_scope: str,
    consent_status: str,
    sensitive: bool,
    shared_with_guardians: bool,
    occurred_at,
) -> None:
    if type not in OBSERVATION_TYPES:
        raise ValidationError("Tipo de observación inválido.")

    if status not in OBSERVATION_STATUSES:
        raise ValidationError("Estado de observación inválido.")

    if severity not in SEVERITY_LEVELS:
        raise ValidationError("Severidad inválida.")

    if visibility_scope not in VISIBILITY_SCOPES:
        raise ValidationError("Visibilidad inválida.")

    if consent_status not in CONSENT_STATUSES:
        raise ValidationError("Estado de consentimiento inválido.")

    if _is_blank(title) or _is_blank(summary):
        raise ValidationError("Título y descripción son obligatorios.")

    if occurred_at and occurred_at > timezone.now():
        raise ValidationError("La fecha de ocurrencia no puede estar en el futuro.")

    if sensitive and shared_with_guardians and consent_status != "CONCEDIDO":
        raise ValidationError("No se puede compartir información sensible sin consentimiento concedido.")

    if shared_with_guardians and consent_status == "NO_APLICA":
        raise ValidationError("Debe registrar consentimiento (pendiente/concedido/revocado) antes de compartir.")


def validate_visibility_transition(*, current_scope: str, new_scope: str, ctx: ValidationCtx) -> None:
    if new_scope not in VISIBILITY_SCOPES:
        raise ValidationError("Visibilidad inválida.")

    # Reglas mínimas
    if new_scope == "INTERNAL" and not ctx.actor_is_staff:
        raise PermissionDenied("Solo personal autorizado puede marcar observaciones como internas.")


def validate_status_transition(*, current: str, new: str) -> None:
    if new not in OBSERVATION_STATUSES:
        raise ValidationError("Estado inválido.")

    if current == "CERRADA" and new == "ABIERTA":
        return


# ======================================================
# Validaciones de adjuntos
# ======================================================
def validate_attachment(file: UploadedFile) -> None:
    if not file:
        raise ValidationError("Archivo requerido.")

    max_mb = getattr(settings, "OBS_MAX_ATTACHMENT_MB", DEFAULT_MAX_ATTACHMENT_MB)
    if file.size and file.size > max_mb * 1024 * 1024:
        raise ValidationError(f"El archivo excede {max_mb}MB.")

    ctype = getattr(file, "content_type", "") or ""
    if not any(ctype.startswith(prefix) for prefix in DEFAULT_ALLOWED_MIME_PREFIXES):
        raise ValidationError("Tipo de archivo no permitido.")


# ======================================================
# FollowUp / Action
# ======================================================
def validate_followup_payload(*, title: str, status: str, due_at, completed_at) -> None:
    if _is_blank(title):
        raise ValidationError("El título del seguimiento es obligatorio.")

    if status not in FOLLOWUP_STATUSES:
        raise ValidationError("Estado de seguimiento inválido.")

    if status == "CUMPLIDO" and not completed_at:
        raise ValidationError("Seguimiento cumplido requiere 'completed_at'.")
    if status != "CUMPLIDO" and completed_at:
        raise ValidationError("'completed_at' debe ser nulo salvo estado CUMPLIDO.")

    if due_at and due_at < timezone.now().replace(hour=0, minute=0, second=0, microsecond=0):
        pass


def validate_action_payload(*, type: str, compliance: str, due_at, fulfilled_at) -> None:
    if type not in ACTION_TYPES:
        raise ValidationError("Tipo de acción inválido.")

    if compliance not in COMPLIANCE_VALUES:
        raise ValidationError("Valor de cumplimiento inválido.")

    if compliance == "NO_APLICA" and fulfilled_at:
        raise ValidationError("NO_APLICA exige 'fulfilled_at' nulo.")
    if compliance != "NO_APLICA" and not fulfilled_at:
        raise ValidationError("Cumplimiento definido exige 'fulfilled_at' no nulo.")
