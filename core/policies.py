from __future__ import annotations

from typing import Any

def is_staffish(user: Any) -> bool:
    return bool(getattr(user, "is_staff", False) or getattr(user, "is_superuser", False))

def can_manage_core(user: Any) -> bool:
    """Permite crear/editar/eliminar en Core (flags, settings, banners, mantenimiento, tokens)."""
    return is_staffish(user)

def can_view_secret_settings(user: Any) -> bool:
    """Ver valores de settings marcados como secretos."""
    return is_staffish(user)

def can_read_core(user: Any) -> bool:
    """Acceso de lectura a endpoints de Core."""
    return bool(getattr(user, "is_authenticated", False))
