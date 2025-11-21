from __future__ import annotations

from typing import Iterable, Optional

from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..policies import (
    can_edit_record,
    can_edit_session,
    can_view_record,
    can_view_session,
    is_staffish,
)


# ======================================================
# Utilidades de scopes
# ======================================================
def _collect_user_scopes(user) -> set[str]:
    scopes: set[str] = set()
    for attr in ("scopes", "oauth_scopes", "token_scopes"):
        val = getattr(user, attr, None)
        if isinstance(val, (list, tuple, set)):
            scopes.update(str(v) for v in val)
    for name in ("asistencia.view", "asistencia.manage"):
        try:
            if user.has_perm(name):
                scopes.add(name)
        except Exception:
            pass
    return scopes


def user_has_any_scope(user, required: Iterable[str] | None) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    if not required:
        return True
    user_scopes = _collect_user_scopes(user)
    return any(s in user_scopes for s in required)


# ======================================================
# Permisos de alto nivel por scope
# ======================================================
class HasAttendanceScope(BasePermission):
    """
    - Métodos seguros: requieren alguno de `required_scopes_any_read` (default: ["asistencia.view"]).
    - Métodos de escritura: requieren alguno de `required_scopes_any_write` (default: ["asistencia.manage"]).
    - Superusers siempre pasan.
    """

    default_read_scopes = ("asistencia.view",)
    default_write_scopes = ("asistencia.manage",)

    def has_permission(self, request, view):
        if is_staffish(request.user):
            return True

        read_req = getattr(view, "required_scopes_any_read", self.default_read_scopes)
        write_req = getattr(view, "required_scopes_any_write", self.default_write_scopes)

        if request.method in SAFE_METHODS:
            return user_has_any_scope(request.user, read_req)
        return user_has_any_scope(request.user, write_req)


# ======================================================
# Permisos finos por objeto (aplican política)
# ======================================================
class AttendanceAccessPermission(BasePermission):
    """
    Ver / Editar por objeto usando las políticas.
    (Se usa junto a HasAttendanceScope)
    """

    def has_object_permission(self, request, view, obj):
        from ..models.domain import AttendanceSession, AttendanceRecord, AttendanceJustification

        if isinstance(obj, AttendanceSession):
            return can_view_session(request.user, obj) if request.method in SAFE_METHODS else can_edit_session(request.user, obj)

        if isinstance(obj, AttendanceRecord):
            return can_view_record(request.user, obj) if request.method in SAFE_METHODS else can_edit_record(request.user, obj)

        if isinstance(obj, AttendanceJustification):
            return request.method in SAFE_METHODS

        return False
