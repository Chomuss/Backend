from __future__ import annotations

from typing import Iterable, Set

from django.conf import settings
from rest_framework import permissions


# ======================================================
# Helpers
# ======================================================
def _iterable(obj) -> list:
    if obj is None:
        return []
    if isinstance(obj, (list, tuple, set)):
        return list(obj)
    return [obj]


def _extract_scopes_from_jwt(request) -> set[str]:
    """
    Intenta extraer 'scopes' desde el token JWT de SimpleJWT:
    - "scope": string con scopes separados por espacios
    - "scopes": lista de strings
    - "permissions": lista de strings (fallback)
    """
    auth = getattr(request, "auth", None)
    scopes: set[str] = set()
    if isinstance(auth, dict):
        if "scope" in auth and isinstance(auth["scope"], str):
            scopes.update(s.strip() for s in auth["scope"].split() if s.strip())
        for key in ("scopes", "permissions"):
            val = auth.get(key)
            if isinstance(val, (list, tuple, set)):
                scopes.update(str(s).strip() for s in val if str(s).strip())
    return scopes


def _scopes_from_settings(scope_keys: Iterable[str]) -> set[str]:
    """
    Permite mapear llaves lógicas a scopes reales desde settings.ACADEMICO_SCOPES_MAP
    Por defecto, usa identidad (clave->scope).
    """
    conf = getattr(settings, "ACADEMICO_SCOPES_MAP", {})
    out: set[str] = set()
    for key in scope_keys or []:
        mapped = conf.get(key, key)
        if isinstance(mapped, (list, tuple, set)):
            out.update(mapped)
        else:
            out.add(mapped)
    return out


def _user_scopes_from_request(request) -> Set[str]:
    """
    Scopes “efectivos” del usuario:
    - scopes del JWT
    - más scopes derivados de permisos Django según settings.ACADEMICO_SCOPE_TO_PERMS
    """
    u = getattr(request, "user", None)
    token_scopes = _extract_scopes_from_jwt(request)
    user_scopes: set[str] = set(token_scopes)

    scope_to_perms = getattr(settings, "ACADEMICO_SCOPE_TO_PERMS", {})
    if u and u.is_authenticated:
        for scope, perms in scope_to_perms.items():
            if any(u.has_perm(p) for p in _iterable(perms)):
                user_scopes.add(scope)

    return user_scopes


def _is_teacher(user) -> bool:
    """
    Intenta detectar rol docente:
    - atributo booleano user.is_teacher
    - o pertenencia a grupos 'docentes' / 'profesores' (case-insensitive)
    """
    if not user or not user.is_authenticated:
        return False
    if getattr(user, "is_teacher", False):
        return True
    try:
        return user.groups.filter(name__iregex=r"^(docentes?|profesores?)$").exists()
    except Exception:
        return False


# ======================================================
# HasScope base
# ======================================================
class HasScope(permissions.BasePermission):
    """
    Verifica scopes requeridos; acepta:
      - view.required_scopes_all: iterable (deben estar todos)
      - view.required_scopes_any: iterable (al menos uno)
    Superuser y staff bypass (configurable por settings.ACADEMICO_SCOPE_BYPASS_STAFF=True).
    También permite mapear scopes lógicos vía settings.ACADEMICO_SCOPES_MAP.
    """

    bypass_staff = getattr(settings, "ACADEMICO_SCOPE_BYPASS_STAFF", True)

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False

        if self.bypass_staff and (u.is_superuser or u.is_staff):
            return True

        need_all = _scopes_from_settings(getattr(view, "required_scopes_all", []))
        need_any = _scopes_from_settings(getattr(view, "required_scopes_any", []))

        user_scopes = _user_scopes_from_request(request)

        if need_all and not need_all.issubset(user_scopes):
            return False
        if need_any and not (user_scopes & need_any):
            return False

        return True


class CanViewAcademico(HasScope):
    required_scopes_any = ("academico.view",)


class CanManageAcademico(HasScope):
    required_scopes_any = ("academico.manage", "academico.admin")


class CanRollover(HasScope):
    required_scopes_any = ("academico.rollover", "academico.admin")


class CanSchedule(HasScope):
    required_scopes_any = ("academico.schedule", "academico.admin")


# ======================================================
# NUEVO: Lectura para todos con scope de lectura; edición sólo docentes o manage/admin
# ======================================================
class AcademicReadOnlyOrTeacherEdit(permissions.BasePermission):
    """
    Permite:
      - Métodos de lectura (SAFE_METHODS): si el usuario tiene scope de lectura
        (academico.view) o manage/admin. También respeta el bypass para staff/superuser.
      - Métodos de escritura: si el usuario es docente (_is_teacher) o tiene scopes
        de edición/gestión (academico.manage|academico.admin|academico.edit).

    Integra:
      - JWT scopes
      - Mapeo de permisos Django vía settings.ACADEMICO_SCOPE_TO_PERMS
      - Bypass configurable: settings.ACADEMICO_SCOPE_BYPASS_STAFF (default True)
    """

    bypass_staff = getattr(settings, "ACADEMICO_SCOPE_BYPASS_STAFF", True)

    READ_SCOPES = ("academico.view", "academico.manage", "academico.admin")
    WRITE_SCOPES = ("academico.manage", "academico.admin", "academico.edit")

    def has_permission(self, request, view) -> bool:
        u = request.user
        if not (u and u.is_authenticated):
            return False

        if self.bypass_staff and (u.is_superuser or u.is_staff):
            return True

        user_scopes = _user_scopes_from_request(request)

        if request.method in permissions.SAFE_METHODS:
            need_any = set(_scopes_from_settings(self.READ_SCOPES))
            return bool(user_scopes & need_any)

        if _is_teacher(u):
            return True

        need_any_write = set(_scopes_from_settings(self.WRITE_SCOPES))
        return bool(user_scopes & need_any_write)

    def has_object_permission(self, request, view, obj) -> bool:
        return self.has_permission(request, view)
