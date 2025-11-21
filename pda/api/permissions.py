from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..policies import is_pda_admin


class IsOwnerOrStaff(BasePermission):
    """
    Permite acceso si el request.user es staff/admin
    o si el objeto tiene atributo 'user' y coincide.
    """

    def has_object_permission(self, request, view, obj) -> bool:
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        if is_pda_admin(user):
            return True
        obj_user_id = getattr(obj, "user_id", None)
        return obj_user_id is not None and obj_user_id == user.id

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated)


class IsPDAAdmin(BasePermission):
    """
    Requiere rol/permiso de administración de PDA.
    """

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        return is_pda_admin(user)
