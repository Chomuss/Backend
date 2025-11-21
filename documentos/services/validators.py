from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional

from django.core.exceptions import ValidationError

from ..models.domain import (
    DocumentTemplate,
    TEMPLATE_FORMATS,
    RENDER_ENGINES,
    DOC_STATUSES,
    VISIBILITY_SCOPES,
    SHARE_CHANNELS,
)

@dataclass
class ValidationResult:
    ok: bool
    detail: str = ""

# ------------------------------
# Helpers
# ------------------------------
def _require_in(value: str, allowed: tuple[str, ...], label: str) -> None:
    if value not in allowed:
        raise ValidationError(f"{label} inválido.")

# ------------------------------
# Plantillas
# ------------------------------
def validate_template_payload(*, code: str, format: str, engine: str) -> ValidationResult:
    if not code or len(code) < 2:
        return ValidationResult(False, "code es obligatorio.")
    try:
        _require_in(format, TEMPLATE_FORMATS, "format")
        _require_in(engine, RENDER_ENGINES, "engine")
    except ValidationError as e:
        return ValidationResult(False, str(e))
    return ValidationResult(True)

# ------------------------------
# Documentos
# ------------------------------
def validate_visibility(scope: str) -> ValidationResult:
    try:
        _require_in(scope, VISIBILITY_SCOPES, "visibility_scope")
    except ValidationError as e:
        return ValidationResult(False, str(e))
    return ValidationResult(True)

def validate_status(status: str) -> ValidationResult:
    try:
        _require_in(status, DOC_STATUSES, "status")
    except ValidationError as e:
        return ValidationResult(False, str(e))
    return ValidationResult(True)

def validate_document_payload(
    *,
    title: str,
    status: str = "DRAFT",
    visibility_scope: str = "INTERNAL",
) -> ValidationResult:
    if not title or not title.strip():
        return ValidationResult(False, "title es obligatorio.")
    sv = validate_visibility(visibility_scope)
    if not sv.ok:
        return sv
    st = validate_status(status)
    if not st.ok:
        return st
    return ValidationResult(True)

def validate_render_request(*, template: DocumentTemplate | None, context: Optional[Mapping[str, Any]]) -> ValidationResult:
    if template is None:
        return ValidationResult(False, "La observación no tiene plantilla asociada.")
    if not template.is_active or template.is_deleted:
        return ValidationResult(False, "La plantilla no está activa.")
    if context is not None and not isinstance(context, Mapping):
        return ValidationResult(False, "context debe ser un objeto (dict).")
    return ValidationResult(True)

# ------------------------------
# Compartición
# ------------------------------
def validate_share_payload(*, channel: str, audience: Mapping[str, Any] | None = None) -> ValidationResult:
    try:
        _require_in(channel, SHARE_CHANNELS, "channel")
    except ValidationError as e:
        return ValidationResult(False, str(e))
    audience = audience or {}
    if channel == "EMAIL":
        emails = audience.get("emails") or []
        if not isinstance(emails, list) or not emails:
            return ValidationResult(False, "Para EMAIL debe indicar audience.emails (lista).")
    return ValidationResult(True)
