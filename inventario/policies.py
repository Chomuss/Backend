from __future__ import annotations

from typing import Any


def _is_auth(u: Any) -> bool:
    return bool(getattr(u, "is_authenticated", False))


def is_staffish(u: Any) -> bool:
    return _is_auth(u) and (getattr(u, "is_staff", False) or getattr(u, "is_superuser", False))


def has_perm(u: Any, codename: str) -> bool:
    if not _is_auth(u):
        return False
    try:
        return u.has_perm(codename)
    except Exception:
        return False


# --------------------------
# Capacidades de negocio
# --------------------------
def can_view_inventory(u: Any) -> bool:
    return _is_auth(u)


def can_manage_catalog(u: Any) -> bool:
    return is_staffish(u) or has_perm(u, "inventario.manage_catalog")


def can_move_stock(u: Any) -> bool:
    return is_staffish(u) or has_perm(u, "inventario.move_stock")


def can_adjust_inventory(u: Any) -> bool:
    return is_staffish(u) or has_perm(u, "inventario.adjust_inventory")


def can_manage_reservations(u: Any) -> bool:
    return is_staffish(u) or has_perm(u, "inventario.manage_reservations")


def can_export_inventory(u: Any) -> bool:
    return is_staffish(u) or has_perm(u, "inventario.export_inventory")
