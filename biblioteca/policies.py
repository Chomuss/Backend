from __future__ import annotations

from typing import Any

from django.conf import settings


# ======================================================
# Helpers de rol/permiso
# ======================================================
def is_staffish(user: Any) -> bool:
    """Admin o superuser."""
    return bool(getattr(user, "is_staff", False) or getattr(user, "is_superuser", False))


def is_in_group(user: Any, group_name: str) -> bool:
    try:
        return user.groups.filter(name__iexact=group_name).exists()
    except Exception:
        return False


def is_librarian(user: Any) -> bool:
    """
    Se considera 'bibliotecario' si pertenece al grupo configurado o por defecto 'Biblioteca'.
    """
    group = getattr(settings, "BIBLIO_LIBRARIANS_GROUP", "Biblioteca")
    return is_in_group(user, group)


def can_admin_library(user: Any) -> bool:
    """Quién puede crear/editar en la app Biblioteca."""
    return is_staffish(user) or is_librarian(user)


def can_read_library(user: Any) -> bool:
    """Lectura para autenticados (ajusta a gusto)."""
    return bool(getattr(user, "is_authenticated", False))


def can_manage_loans(user: Any) -> bool:
    """Operaciones de préstamos/devoluciones/renovaciones."""
    return can_admin_library(user)


def can_manage_reservations(user: Any) -> bool:
    """Operaciones sobre reservas."""
    return can_admin_library(user)


def can_manage_inventory(user: Any) -> bool:
    """Alta/baja/estado de copias y libros."""
    return can_admin_library(user)


def can_manage_policies(user: Any) -> bool:
    """CRUD de políticas de circulación."""
    return can_admin_library(user)


def can_record_payments(user: Any) -> bool:
    """Registrar pagos de multas."""
    return can_admin_library(user)
