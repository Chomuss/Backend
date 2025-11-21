from __future__ import annotations

from typing import Optional


def _is_auth(user: Optional[object]) -> bool:
    return bool(user and getattr(user, "is_authenticated", False))


def _has_perm(user: Optional[object], codename: str) -> bool:
    return bool(_is_auth(user) and hasattr(user, "has_perm") and user.has_perm(codename))


def is_room_admin(user: Optional[object]) -> bool:
    return bool(
        _is_auth(user)
        and (
            getattr(user, "is_staff", False)
            or getattr(user, "is_superuser", False)
            or _has_perm(user, "sala.manage_spaces")
        )
    )


def can_manage_spaces(user: Optional[object]) -> bool:
    return is_room_admin(user)


def can_book_space(user: Optional[object], space: Optional[object] = None) -> bool:
    # Cualquier usuario autenticado puede reservar por defecto
    return _is_auth(user)


def can_approve_booking(user: Optional[object], booking: Optional[object] = None) -> bool:
    return bool(_is_auth(user) and (getattr(user, "is_staff", False) or _has_perm(user, "sala.approve_booking")))


def can_override_conflicts(user: Optional[object]) -> bool:
    return bool(_is_auth(user) and (getattr(user, "is_superuser", False) or _has_perm(user, "sala.override_conflicts")))


def can_log_occupancy(user: Optional[object], space: Optional[object] = None) -> bool:
    return bool(_is_auth(user) and (getattr(user, "is_staff", False) or _has_perm(user, "sala.log_occupancy")))
