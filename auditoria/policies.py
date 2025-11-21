from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model

User = get_user_model()


# ===========================================
# Políticas de acceso y utilidades
# ===========================================
def is_staffish(user: Any) -> bool:
    return bool(getattr(user, "is_staff", False) or getattr(user, "is_superuser", False))


def has_perm(user: Any, codename: str) -> bool:
    """
    Comprueba permisos sin reventar si el backend de permisos no está configurado.
    Ej: 'auditoria.view_auditevent'
    """
    if not getattr(user, "is_authenticated", False):
        return False
    try:
        return bool(user.has_perm(codename))
    except Exception:
        return is_staffish(user)


def can_view_audit(user: Any) -> bool:
    """
    Ver eventos de auditoría → staff o permiso explícito.
    """
    return is_staffish(user) or has_perm(user, "auditoria.view_auditevent")


def can_export_audit(user: Any) -> bool:
    """
    Exportaciones suelen ser sensibles → restringe a staff o permiso explícito.
    """
    return is_staffish(user) or has_perm(user, "auditoria.export_auditevent")


def can_ingest_audit(user: Any) -> bool:
    """
    Ingesta (crear eventos vía API) → staff o permiso explícito.
    """
    return is_staffish(user) or has_perm(user, "auditoria.add_auditevent")


def can_delete_audit(user: Any) -> bool:
    """
    Purga/Eliminación (muy sensible).
    """
    return is_staffish(user) or has_perm(user, "auditoria.delete_auditevent")


# ===========================================
# Redacciones ligeras
# ===========================================
REDACT_FIELDS = {"ip_address", "actor_email"}


def redact_event_payload(data: dict, *, is_privileged: bool) -> dict:
    """
    Si el usuario NO es privilegiado, oculta campos marcados para redacción.
    (No se usa automáticamente aquí; es útil por si quieres aplicar en vistas.)
    """
    if is_privileged:
        return data
    sanitized = dict(data)
    for f in REDACT_FIELDS:
        if f in sanitized and sanitized[f]:
            sanitized[f] = "***"
    return sanitized
