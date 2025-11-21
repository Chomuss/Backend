from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Optional

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email
from django.utils import timezone

from ..models.domain import (
    FF_ENVIRONMENTS,
    SETTING_TYPES,
    BANNER_LEVELS,
    MAINTENANCE_SCOPES,
)


@dataclass
class ValidationResult:
    ok: bool
    detail: str = ""

def _ok() -> ValidationResult:
    return ValidationResult(ok=True)

def _fail(msg: str) -> ValidationResult:
    return ValidationResult(ok=False, detail=msg)

# ---------------------------
# FeatureFlag
# ---------------------------
def validate_feature_flag_payload(
    *,
    slug: str,
    environment: str = "prod",
    rollout_percentage: int = 100,
    starts_at=None,
    ends_at=None,
) -> ValidationResult:
    if not slug or len(slug) > 64:
        return _fail("slug obligatorio (<=64).")
    if environment not in FF_ENVIRONMENTS:
        return _fail("environment inválido.")
    if not (0 <= int(rollout_percentage) <= 100):
        return _fail("rollout_percentage fuera de rango (0..100).")
    if starts_at and ends_at and starts_at >= ends_at:
        return _fail("Ventana inválida: starts_at >= ends_at.")
    return _ok()

# ---------------------------
# SystemSetting
# ---------------------------
def validate_setting_payload(*, key: str, type: str, value: Any) -> ValidationResult:
    if not key or len(key) > 80:
        return _fail("key obligatorio (<=80).")
    if type not in SETTING_TYPES:
        return _fail("type inválido.")
    try:
        if type == "STRING" and value is not None and not isinstance(value, str):
            return _fail("value debe ser string para type=STRING.")
        if type == "INT" and value is not None and not isinstance(value, int):
            return _fail("value debe ser int para type=INT.")
        if type == "BOOL" and value is not None and not isinstance(value, bool):
            return _fail("value debe ser bool para type=BOOL.")
        if type == "JSON" and value is not None and not isinstance(value, (dict, list)):
            return _fail("value debe ser objeto/lista para type=JSON.")
        if type == "LIST" and value is not None and not isinstance(value, list):
            return _fail("value debe ser lista para type=LIST.")
        if type == "URL" and value:
            URLValidator()(str(value))
        if type == "EMAIL" and value:
            validate_email(str(value))
        if type == "SECRET" and value is not None and len(str(value)) > 4096:
            return _fail("SECRET demasiado largo.")
    except ValidationError as ex:
        return _fail(f"Valor inválido: {ex}")
    return _ok()

# ---------------------------
# BannerMessage
# ---------------------------
def validate_banner_payload(*, title: str, level: str, starts_at=None, ends_at=None) -> ValidationResult:
    if not title:
        return _fail("title obligatorio.")
    if level not in BANNER_LEVELS:
        return _fail("level inválido.")
    if starts_at and ends_at and starts_at >= ends_at:
        return _fail("Ventana inválida para el banner.")
    return _ok()

# ---------------------------
# MaintenanceWindow
# ---------------------------
def validate_maintenance_payload(*, scope: str, starts_at, ends_at) -> ValidationResult:
    if scope not in MAINTENANCE_SCOPES:
        return _fail("scope inválido.")
    if not starts_at or not ends_at or starts_at >= ends_at:
        return _fail("Intervalo inválido.")
    if ends_at <= timezone.now():
        return _fail("La ventana ya terminó.")
    return _ok()

# ---------------------------
# ApiToken
# ---------------------------
def validate_token_inputs(*, name: str, scope: str, raw_token: Optional[str]) -> ValidationResult:
    if not name:
        return _fail("name obligatorio.")
    if not scope or len(scope) > 32:
        return _fail("scope inválido (<=32).")
    if raw_token is None or len(raw_token) < 20:
        return _fail("raw_token requerido (>=20 chars).")
    return _ok()

def hash_token(raw_token: str) -> tuple[str, str]:
    """
    Retorna (key_hash, last4) usando SHA256 hex.
    """
    h = sha256(raw_token.encode("utf-8")).hexdigest()
    return h, raw_token[-4:]
