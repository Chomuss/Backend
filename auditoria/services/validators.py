from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable

from ..models.domain import AUDIT_VERBS, AUDIT_OUTCOMES, AUDIT_SEVERITIES


@dataclass(slots=True)
class ValidationResult:
    ok: bool
    detail: str = ""


# -----------------------------
# Normalizadores auxiliares
# -----------------------------
def normalize_tags(tags: Iterable[Any] | None) -> list[str]:
    out: list[str] = []
    if not tags:
        return out
    seen = set()
    for t in tags:
        s = str(t).strip()
        if not s or s in seen:
            continue
        seen.add(s)
        out.append(s[:60])
    return out


def sanitize_context(ctx: Any | None) -> Any:
    """
    Contexto limitado a dict/list/None. Rechaza tipos no serializables
    para evitar errores en JSONField.
    """
    if ctx is None:
        return {}
    if isinstance(ctx, (dict, list)):
        return ctx
    return {"value": str(ctx)}


# -----------------------------
# Validaciones
# -----------------------------
def validate_enum(value: str, allowed: Iterable[str], field: str) -> ValidationResult:
    if value not in allowed:
        return ValidationResult(False, f"{field} inválido.")
    return ValidationResult(True, "")


def validate_event_payload(
    *,
    app: str,
    verb: str,
    outcome: str,
    severity: str,
    occurred_at: datetime | None = None,
) -> ValidationResult:
    if not app or len(app) > 40:
        return ValidationResult(False, "app requerido (<=40).")
    r = validate_enum(verb, AUDIT_VERBS, "verb")
    if not r.ok:
        return r
    r = validate_enum(outcome, AUDIT_OUTCOMES, "outcome")
    if not r.ok:
        return r
    r = validate_enum(severity, AUDIT_SEVERITIES, "severity")
    if not r.ok:
        return r
    if occurred_at and not isinstance(occurred_at, datetime):
        return ValidationResult(False, "occurred_at debe ser datetime.")
    return ValidationResult(True, "")


def validate_changes_list(changes: Iterable[dict[str, Any]] | None) -> ValidationResult:
    """
    Cada item debe contener: field, old_value, new_value (strings o casteables).
    """
    if not changes:
        return ValidationResult(True, "")
    for i, ch in enumerate(changes):
        if "field" not in ch or not str(ch["field"]).strip():
            return ValidationResult(False, f"changes[{i}].field requerido.")
    return ValidationResult(True, "")
