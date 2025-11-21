import re
from django.core.exceptions import ValidationError

CRON_PATTERN = re.compile(r"^\s*([\*/0-9,-]+)\s+([\*/0-9,-]+)\s+([\*/0-9,-]+)\s+([\*/0-9,-]+)\s+([\*/0-9,-]+)(\s+[\*/0-9,-]+)?\s*$")

def validate_cron(expr: str) -> None:
    """Validación sintáctica básica de CRON (5 o 6 campos)."""
    if not expr:
        return
    if not CRON_PATTERN.match(expr):
        raise ValidationError("schedule_cron inválido (formato CRON esperado)")

def validate_slug(slug: str) -> None:
    if not re.match(r"^[a-z0-9-]{3,80}$", slug or ""):
        raise ValidationError("Slug inválido (min 3 chars, a-z, 0-9, '-')")
