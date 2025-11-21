from __future__ import annotations


def _is_auth(user) -> bool:
    return bool(user) and bool(getattr(user, "is_authenticated", False))


def is_pda_admin(user) -> bool:
    """
    Regla amplia: superusuario, staff, permiso 'pda.manage' o en grupo 'pda_admins'.
    Ajusta nombres de permiso/grupo según tu proyecto.
    """
    if not _is_auth(user):
        return False
    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return True
    try:
        if user.has_perm("pda.manage"):
            return True
    except Exception:
        pass
    try:
        return user.groups.filter(name__in=["pda_admins"]).exists()
    except Exception:
        return False


def can_register_device(user) -> bool:
    """Cualquier usuario autenticado puede registrar su dispositivo."""
    return _is_auth(user)


def can_set_my_prefs(user) -> bool:
    """Cualquier usuario autenticado puede actualizar sus preferencias."""
    return _is_auth(user)


def can_manage_shortcuts(user, target_user_id: int | None = None) -> bool:
    """
    Puede gestionar sus propios shortcuts o (si es admin) los de cualquiera.
    Para shortcuts globales (user_id=None) exige admin.
    """
    if not _is_auth(user):
        return False
    if is_pda_admin(user):
        return True
    try:
        return target_user_id is not None and int(getattr(user, "id", 0)) == int(target_user_id)
    except Exception:
        return False


def can_view_device(user, device_user_id: int | None) -> bool:
    """
    Ver un dispositivo: dueño o admin.
    """
    if not _is_auth(user):
        return False
    if is_pda_admin(user):
        return True
    try:
        return device_user_id is not None and int(getattr(user, "id", 0)) == int(device_user_id)
    except Exception:
        return False


def can_read_feed(user) -> bool:
    """Lectura del feed: requiere autenticación."""
    return _is_auth(user)
