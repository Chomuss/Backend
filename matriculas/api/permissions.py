from __future__ import annotations

from typing import Iterable

from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..policies import (
    can_manage_enrollment,
    can_view_enrollment,
    get_policy,
    is_staffish,
    is_teacher,
)


class HasAnyDjangoPerm(BasePermission):
    """
    Permite si el usuario posee cualquiera de los permisos declarados en la vista:
      - required_perms_any = ("app_label.codename", ...)
    Si la vista no define `required_perms_any`, no bloquea.
    """

    def has_permission(self, request, view):
        perms: Iterable[str] = getattr(view, "required_perms_any", ()) or ()
        if not perms:
            return True
        u = request.user
        return bool(u and u.is_authenticated and any(u.has_perm(p) for p in perms))


class EnrollmentAccessPermission(BasePermission):
    """
    Lectura: según políticas (staff, docente del curso, apoderado del estudiante).
    Escritura: restringida (ver EnrollmentManagePermission).
    Úsala junto a IsAuthenticated (lo define tu DRF global).
    """

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return can_view_enrollment(request.user, obj)
        return can_manage_enrollment(request.user, obj)


class EnrollmentManagePermission(BasePermission):
    """
    Escritura/gestión de matrículas:
      - Staff/UTP/Dirección siempre
      - (Opcional) docentes con permiso para terminar, según política
    Para acciones sin objeto (bulk/close-period) valida nivel de usuario; para acciones con objeto,
    además se evalúa relación con el curso mediante `can_manage_enrollment`.
    """

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        pol = get_policy()
        if is_staffish(u):
            return True
        if pol.teacher_can_end and is_teacher(u):
            return True
        return False

    def has_object_permission(self, request, view, obj):
        return can_manage_enrollment(request.user, obj)
