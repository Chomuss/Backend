from __future__ import annotations

from collections.abc import Iterable
from typing import FrozenSet

from rest_framework.permissions import SAFE_METHODS, BasePermission

from .. import policies as pol


# =========================
# Helpers
# =========================
def user_in_any_group(user, group_names: Iterable[str]) -> bool:
    if not user or not user.is_authenticated:
        return False
    names = set(group_names or [])
    if not names:
        return False
    return user.groups.filter(name__in=list(names)).exists()


def user_has_any_perm(user, perm_codes: Iterable[str]) -> bool:
    return any(user.has_perm(code) for code in (perm_codes or []))


def user_roles(user) -> FrozenSet[str]:
    """
    Deriva roles a partir de flags y nombres de grupos.
    """
    roles: set[str] = set()
    if getattr(user, "is_teacher", False):
        roles.add(pol.ROLE_DOCENTE)
    if getattr(user, "is_guardian", False):
        roles.add(pol.ROLE_APODERADO)
    if getattr(user, "is_staff_aux", False):
        roles.add(pol.ROLE_AUXILIAR)
    group_names = set(user.groups.values_list("name", flat=True))
    roles.update(group_names.intersection(pol.ALL_ROLES))
    if getattr(user, "is_staff", False):
        roles.add(pol.ROLE_DIRECCION)
    return frozenset(roles)


# =========================
# Permisos básicos
# =========================
class IsAuthenticatedAndActive(BasePermission):
    """Usuario autenticado y activo."""
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_active)


class IsStaffOrReadOnly(BasePermission):
    """Solo staff puede escribir; lectura pública o autenticada según vista."""
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_staff)


class IsSelf(BasePermission):
    """El usuario solo puede acceder a su propio objeto."""
    def has_object_permission(self, request, view, obj):
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(obj, "id", None) == request.user.id
        )


class IsAdminOrSelf(BasePermission):
    """Admin/staff siempre; si no, solo el propio usuario."""
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated)

    def has_object_permission(self, request, view, obj):
        u = request.user
        if not u or not u.is_authenticated:
            return False
        if u.is_staff or u.is_superuser:
            return True
        return getattr(obj, "id", None) == u.id


# =========================
# Scopes por rol
# =========================
class HasScope(BasePermission):
    """
    Verifica scopes de negocio definidos en `usuarios/policies.py`.
    Uso en la vista:
      required_scopes = {"list": ["users.view"], "create": ["users.manage"], ...}
    Si no hay mapping por acción, intenta `required_scopes_default`.
    """
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False

        action = getattr(view, "action", None)
        scope_map = getattr(view, "required_scopes", {}) or {}
        default_scopes = getattr(view, "required_scopes_default", []) or []
        required = scope_map.get(action, default_scopes)

        if not required:
            return True 

        roles = user_roles(u)
        if pol.ROLE_SUPERADMIN in roles or getattr(u, "is_superuser", False):
            return True

        for role in roles:
            if all(pol.role_has_scope(role, sc) for sc in required):
                return True
        return False

    def has_object_permission(self, request, view, obj):
        """
        Hook para reglas object-level (p. ej. same_school).
        Aquí dejamos passthrough (True) por defecto porque depende de atributos
        del modelo (school_id, course.teacher_id, etc.). Implementa en tus ViewSets
        usando `get_object()` + validaciones adicionales si aplica.
        """
        return True


class IsTeacher(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and (getattr(u, "is_teacher", False) or pol.ROLE_DOCENTE in user_roles(u)))


class IsGuardian(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and (getattr(u, "is_guardian", False) or pol.ROLE_APODERADO in user_roles(u)))


class IsDirectorOrUtp(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        roles = user_roles(u)
        return pol.ROLE_DIRECCION in roles or pol.ROLE_UTP in roles


# =========================
# Chequeos genéricos
# =========================
class InRequiredGroups(BasePermission):
    """
    Permiso parametrizable:
      required_groups = ("docentes", "direccion")
    Si el string coincide con roles de `policies`, también se acepta.
    """
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        required = getattr(view, "required_groups", ()) or ()
        expanded = set(required)
        expanded.update(set(required).intersection(pol.ALL_ROLES))
        if not expanded:
            return True
        return user_in_any_group(u, expanded)


class HasAnyDjangoPerm(BasePermission):
    """
    Chequea cualquier permiso Django declarado en la vista:
      required_perms_any = ("app_label.codename", ...)
    """
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        perms = getattr(view, "required_perms_any", ()) or ()
        if not perms:
            return True
        return user_has_any_perm(u, perms)
