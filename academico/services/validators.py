from __future__ import annotations

import re
from typing import Optional

from django.core.exceptions import ValidationError
from django.utils import timezone

from ..models.domain import TeacherRole
from ..policies import (
    CFG,
    normalize_section as _normalize_section,
    validate_capacity as _validate_capacity,
    validate_grade as _validate_grade,
    validate_weekly_hours as _validate_weekly_hours,
    validate_period_dates as _validate_period_dates,
)


# ======================================================
# Normalizaciones
# ======================================================
def coerce_grade(value: int) -> int:
    """
    Normaliza y valida el nivel (0–13).
    """
    try:
        g = int(value)
    except Exception as exc:
        raise ValidationError("Nivel inválido.") from exc
    _validate_grade(g)
    return g


def coerce_section(value: str) -> str:
    """
    Normaliza sección a MAYÚSCULAS y valida patrón permitido.
    """
    return _normalize_section((value or "").strip())


_SUBJECT_CODE_RE = re.compile(r"^[A-Z0-9]{2,12}$")


def coerce_subject_code(value: str) -> str:
    """
    Normaliza código de asignatura a MAYÚSCULAS y valida patrón (2–12 alfanumérico).
    """
    code = (value or "").strip().upper()
    if not _SUBJECT_CODE_RE.match(code):
        raise ValidationError("Código de asignatura inválido (use 2–12 caracteres A–Z/0–9).")
    return code


def coerce_alias(value: Optional[str]) -> str:
    """
    Limpia alias visible (sin validar unicidad/longitud de modelo, eso queda al ORM).
    """
    return (value or "").strip()


# ======================================================
# Validaciones puntuales (wrappers de policies)
# ======================================================
def validate_capacity(value: int) -> int:
    _validate_capacity(int(value))
    return int(value)


def validate_weekly_hours(value: int) -> int:
    _validate_weekly_hours(int(value))
    return int(value)


def validate_period_dates(start, end) -> None:
    _validate_period_dates(start, end)


def validate_role(value: str) -> str:
    """
    Valida rol docente permitido.
    """
    v = (value or "").strip().upper()
    valid = {c for c, _ in TeacherRole.choices}
    if v not in valid:
        raise ValidationError(f"Rol inválido. Use uno de: {', '.join(sorted(valid))}.")
    return v


# ======================================================
# Helpers de fechas
# ======================================================
def coerce_date(value) -> timezone.datetime.date:
    """
    Convierte a date (admite date/datetime/str ISO). Lanza ValidationError si no puede.
    """
    if value is None:
        return timezone.localdate()
    if hasattr(value, "date"):  # datetime -> date
        try:
            return value.date()
        except Exception:
            pass
    # Intento de parseo simple ISO (YYYY-MM-DD)
    if isinstance(value, str):
        try:
            return timezone.datetime.fromisoformat(value).date()
        except Exception:
            try:
                # soporte directo YYYY-MM-DD
                y, m, d = map(int, value.split("-"))
                return timezone.datetime(year=y, month=m, day=d).date()
            except Exception as exc:
                raise ValidationError("Fecha inválida (use ISO YYYY-MM-DD).") from exc
    # date?
    try:
        return value  # si ya es date
    except Exception as exc:
        raise ValidationError("Fecha inválida.") from exc


def coerce_datetime(value) -> timezone.datetime:
    """
    Convierte a datetime con tz (asume settings.USE_TZ=True).
    """
    if value is None:
        return timezone.now()
    if isinstance(value, timezone.datetime):
        return value if timezone.is_aware(value) else timezone.make_aware(value)
    if isinstance(value, str):
        try:
            dt = timezone.datetime.fromisoformat(value)
            return dt if timezone.is_aware(dt) else timezone.make_aware(dt)
        except Exception as exc:
            raise ValidationError("Fecha/hora inválida (use ISO 8601).") from exc
    raise ValidationError("Fecha/hora inválida.")


__all__ = [
    "coerce_grade",
    "coerce_section",
    "coerce_subject_code",
    "coerce_alias",
    "validate_capacity",
    "validate_weekly_hours",
    "validate_period_dates",
    "validate_role",
    "coerce_date",
    "coerce_datetime",
]
