from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError

from ..models.constraints import CHANNELS, NOTIF_PRIORITIES, NOTIF_STATUSES, ATTEMPT_STATUSES


@dataclass
class ValidResult:
    ok: bool
    detail: str = ""


def _ok() -> ValidResult:
    return ValidResult(True, "")


def _fail(msg: str) -> ValidResult:
    return ValidResult(False, msg)


# -------------------------------
# Validadores de payloads
# -------------------------------
def validate_template_payload(
    *, code: str, name: str, channel: str, locale: str, body: str, version: int | None = None
) -> ValidResult:
    if not code or not name or not body:
        return _fail("code, name y body son obligatorios.")
    if channel not in CHANNELS:
        return _fail("channel inválido.")
    if version is not None and version < 1:
        return _fail("version debe ser >= 1.")
    if not locale:
        return _fail("locale es obligatorio.")
    return _ok()


def validate_subscription_payload(
    *, channel: str, topic_slug: str, user_id: int | None, recipient: str | None
) -> ValidResult:
    if channel not in CHANNELS:
        return _fail("channel inválido.")
    if not topic_slug:
        return _fail("topic_slug es obligatorio.")
    if not user_id and not (recipient or "").strip():
        return _fail("Debe indicar user_id o recipient.")
    return _ok()


def validate_notification_payload(
    *,
    channel: str,
    priority: str,
    recipient: str,
    subject: str | None = None,
    status: str | None = None,
) -> ValidResult:
    if channel not in CHANNELS:
        return _fail("channel inválido.")
    if priority not in NOTIF_PRIORITIES:
        return _fail("priority inválida.")
    if status and status not in NOTIF_STATUSES:
        return _fail("status inválido.")
    if not (recipient or "").strip():
        return _fail("recipient es obligatorio.")

    # Validaciones suaves por canal
    if channel == "EMAIL":
        try:
            validate_email(recipient)
        except DjangoValidationError:
            return _fail("recipient no es un email válido.")
        # Asunto sugerido para email
        if subject is not None and len(subject) > 160:
            return _fail("subject demasiado largo (max 160).")
    elif channel == "SMS":
        if len(recipient) < 6:
            return _fail("recipient inválido para SMS.")
    elif channel == "PUSH":
        if len(recipient) < 10:
            return _fail("recipient inválido para PUSH token.")
    elif channel == "WEBHOOK":
        if not (recipient.startswith("http://") or recipient.startswith("https://")):
            return _fail("recipient debe ser URL para WEBHOOK.")
    return _ok()


def validate_attempt_payload(*, status: str, provider: str) -> ValidResult:
    if status not in ATTEMPT_STATUSES:
        return _fail("status de intento inválido.")
    if not provider:
        return _fail("provider es obligatorio.")
    return _ok()


def validate_endpoint_settings(*, channel: str, provider: str, settings_json: Mapping[str, Any] | None) -> ValidResult:
    if channel not in CHANNELS:
        return _fail("channel inválido.")
    if not provider:
        return _fail("provider es obligatorio.")
    if settings_json is not None and not isinstance(settings_json, (dict,)):
        return _fail("settings_json debe ser objeto JSON.")
    return _ok()
