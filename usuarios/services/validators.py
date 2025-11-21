from __future__ import annotations

import re
import string
from dataclasses import dataclass
from typing import Iterable, Optional

from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator
from django.utils.translation import gettext_lazy as _
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


# =========================
# Utilidades base
# =========================
def strip_to_none(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    v = value.strip()
    return v or None


def clean_spaces(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    return " ".join(value.split())


# =========================
# Nombres propios
# =========================
_PARTICLES_LOWER: set[str] = {
    "de",
    "del",
    "la",
    "las",
    "los",
    "y",
    "da",
    "das",
    "do",
    "dos",
    "van",
    "von",
    "di",
    "du",
    "mac",
    "mc",
}


def smart_title(value: Optional[str]) -> Optional[str]:
    """
    Title-case sensible para nombres en español, preservando partículas en minúscula.
    """
    if value is None:
        return None
    value = clean_spaces(value.lower())
    if not value:
        return value
    tokens = value.split(" ")
    out: list[str] = []
    for i, t in enumerate(tokens):
        if not t:
            continue
        if t in _PARTICLES_LOWER and i != 0:
            out.append(t)
            continue
        if len(t) >= 2 and t.isalpha() and t == t.upper():
            out.append(t)
            continue
        out.append(t[0].upper() + t[1:] if len(t) > 1 else t.upper())
    return " ".join(out)


# =========================
# Username
# =========================
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,30}$")


def validate_username(username: str) -> str:
    """
    - 3..30 chars, alfanumérico con . _ -
    - no todo numérico
    - no forma de email
    """
    u = strip_to_none(username)
    if not u:
        raise ValidationError(_("El nombre de usuario es obligatorio."))
    if not _USERNAME_RE.match(u):
        raise ValidationError(
            _("Usuario inválido. Use 3–30 caracteres [letras, números, . _ -].")
        )
    if u.isdigit():
        raise ValidationError(_("El usuario no puede ser solo números."))
    if "@" in u:
        raise ValidationError(_("El usuario no debe tener formato de email."))
    return u


# =========================
# Email
# =========================
_email_validator = EmailValidator(message=_("Email inválido."))


def normalize_email(email: Optional[str]) -> Optional[str]:
    if email is None:
        return None
    email = email.strip().lower()
    return email or None


def validate_email(
    email: Optional[str],
    *,
    blacklist_domains: Iterable[str] | None = None,
    whitelist_domains: Iterable[str] | None = None,
) -> Optional[str]:
    """
    Normaliza y valida email.
    - Formato RFC
    - Dominio no en blacklist (si se especifica)
    - Dominio en whitelist (si se especifica)
    """
    email = normalize_email(email)
    if not email:
        return None
    _email_validator(email)
    domain = email.split("@", 1)[1]
    if blacklist_domains and domain in set(d.lower() for d in blacklist_domains):
        raise ValidationError(_("Dominio de email no permitido."))
    if whitelist_domains and domain not in set(d.lower() for d in whitelist_domains):
        raise ValidationError(_("Dominio de email fuera de la lista permitida."))
    return email


# =========================
# Teléfono
# =========================
def normalize_phone(phone: Optional[str], *, default_country_code: Optional[str] = None) -> Optional[str]:
    """
    Limpia espacios, guiones y paréntesis.
    - Mantiene '+' si existe.
    - Si no hay '+' y se entrega default_country_code (p.ej. '56'), lo antepone.
    """
    if phone is None:
        return None
    raw = phone.strip()
    if not raw:
        return None
    # eliminar caracteres no numéricos salvo '+'
    digits = "".join(ch for ch in raw if ch.isdigit())
    has_plus = raw.lstrip().startswith("+")
    if not digits:
        return None
    if has_plus:
        return f"+{digits}"
    if default_country_code:
        return f"+{default_country_code}{digits}"
    return digits  # se aceptará y se validará longitud


def validate_phone(phone: Optional[str]) -> Optional[str]:
    """
    Acepta:
    - '+{7..15 dígitos}' o '{7..15 dígitos}' (si ya normalizado).
    """
    if phone is None:
        return None
    p = phone.strip()
    if not p:
        return None
    # quitar '+' para conteo
    d = p[1:] if p.startswith("+") else p
    if not d.isdigit():
        raise ValidationError(_("Teléfono inválido: solo dígitos (y '+' opcional)."))
    if not (7 <= len(d) <= 15):
        raise ValidationError(_("Teléfono inválido: largo debe ser 7 a 15 dígitos."))
    return p


# =========================
# Timezone / Language
# =========================
def validate_timezone(tz: Optional[str]) -> Optional[str]:
    if tz is None:
        return None
    tz = tz.strip()
    if not tz:
        return None
    try:
        ZoneInfo(tz)
    except ZoneInfoNotFoundError as exc:
        raise ValidationError(_("Zona horaria inválida.")) from exc
    return tz


def validate_language(lang: Optional[str], *, allowed: Iterable[str] | None = None) -> Optional[str]:
    """
    Valida código de idioma. Por defecto acepta 'es', 'es-cl', 'en'.
    """
    if lang is None:
        return None
    l = lang.strip().lower()
    if not l:
        return None
    allowed_set = set(allowed) if allowed else {"es", "es-cl", "en"}
    if l not in allowed_set:
        raise ValidationError(_("Idioma no permitido."))
    return l


# =========================
# RUT — normalización y DV
# =========================
_RUT_BODY_RE = re.compile(r"^\d{7,8}$")
_RUT_RE = re.compile(r"^\d{7,8}-[\dkK]$")


def _rut_compute_dv(body: str) -> str:
    """
    DV por módulo 11. body solo dígitos (7..8).
    """
    seq = [2, 3, 4, 5, 6, 7]
    s = 0
    for i, ch in enumerate(reversed(body)):
        s += int(ch) * seq[i % len(seq)]
    r = 11 - (s % 11)
    if r == 11:
        return "0"
    if r == 10:
        return "K"
    return str(r)


def normalize_rut(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    v = value.replace(".", "").replace(" ", "").upper()
    if not v:
        return None
    if "-" not in v and len(v) >= 2 and _RUT_BODY_RE.match(v[:-1]):
        v = f"{v[:-1]}-{v[-1]}"
    return v


def validate_rut(value: Optional[str]) -> Optional[str]:
    v = strip_to_none(value)
    if v is None:
        return None
    v = normalize_rut(v)
    if not v or not _RUT_RE.match(v):
        raise ValidationError(_("RUT inválido. Formato esperado: 12345678-9"))
    body, dv = v.split("-")
    if _rut_compute_dv(body) != dv.upper():
        raise ValidationError(_("RUT inválido: dígito verificador no coincide."))
    return v


# =========================
# Contraseñas
# =========================
_SYMBOLS = set(string.punctuation)


@dataclass(frozen=True)
class PasswordPolicy:
    min_length: int = 10
    require_upper: bool = True
    require_lower: bool = True
    require_digit: bool = True
    require_symbol: bool = True
    forbid_substrings: tuple[str, ...] = ()


def validate_password_strength(password: str, *, policy: PasswordPolicy, context: dict | None = None) -> None:
    """
    Validador adicional a los de Django.
    - Longitud mínima, categorías, y substrings prohibidos (p.ej. username, email local).
    - `context` puede incluir {"username": "...", "email": "..."} para checks extra.
    """
    if not password:
        raise ValidationError(_("La contraseña es obligatoria."))

    errors: list[str] = []
    if len(password) < policy.min_length:
        errors.append(_("Debe tener al menos %(n)d caracteres.") % {"n": policy.min_length})

    if policy.require_upper and not any(c.isupper() for c in password):
        errors.append(_("Debe incluir al menos una mayúscula."))
    if policy.require_lower and not any(c.islower() for c in password):
        errors.append(_("Debe incluir al menos una minúscula."))
    if policy.require_digit and not any(c.isdigit() for c in password):
        errors.append(_("Debe incluir al menos un dígito."))
    if policy.require_symbol and not any(c in _SYMBOLS for c in password):
        errors.append(_("Debe incluir al menos un símbolo."))

    ctx = context or {}
    forbids = list(policy.forbid_substrings)
    username = ctx.get("username")
    email = ctx.get("email")
    if username:
        forbids.append(str(username).lower())
    if email and "@" in email:
        forbids.append(email.split("@", 1)[0].lower())

    low = password.lower()
    for s in forbids:
        s = s.strip().lower()
        if s and s in low:
            errors.append(_("No debe contener información personal evidente."))

    if errors:
        raise ValidationError(errors)


# =========================
# Roles primarios
# =========================
def validate_primary_role_flags(*, is_teacher: bool, is_guardian: bool, is_staff_aux: bool) -> None:
    """
    Restringe a 0 o 1 rol primario marcado.
    """
    count = int(bool(is_teacher)) + int(bool(is_guardian)) + int(bool(is_staff_aux))
    if count > 1:
        raise ValidationError(_("Solo un rol primario puede estar activo a la vez."))


# =========================
# Estado de cuenta vs is_active
# =========================
def normalize_account_status_is_active(*, account_status: str, is_active: bool) -> tuple[str, bool]:
    """
    Devuelve (account_status, is_active) coherentes.
    Activo: ACT/INV → is_active True. SUS/LCK/DAC → is_active False.
    """
    from ..models.choices import AccountStatus

    if account_status in (AccountStatus.SUSPENDED, AccountStatus.LOCKED, AccountStatus.DEACTIVATED):
        return account_status, False
    if account_status in (AccountStatus.ACTIVE, AccountStatus.INVITED):
        return account_status, True
    return account_status, is_active


__all__ = [
    "strip_to_none",
    "clean_spaces",
    "smart_title",
    "validate_username",
    "normalize_email",
    "validate_email",
    "normalize_phone",
    "validate_phone",
    "validate_timezone",
    "validate_language",
    "normalize_rut",
    "validate_rut",
    "PasswordPolicy",
    "validate_password_strength",
    "validate_primary_role_flags",
    "normalize_account_status_is_active",
]
