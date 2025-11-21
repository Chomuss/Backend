from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..models.domain import Reader
from ..policies import (
    can_read_library,
    can_admin_library,
    can_manage_loans,
)


class IsLibrarianOrReadOnly(BasePermission):
    """
    Lectura permitida a quienes puedan leer la biblioteca;
    escritura sólo para 'librarians' (can_admin_library).
    """
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return can_read_library(request.user)
        return can_admin_library(request.user)


class IsStaffOrSelf(BasePermission):
    """
    Acceso de sólo lectura para quienes puedan leer la biblioteca.
    Para operaciones sobre objetos:
      - staff siempre permitido
      - 'self': si el objeto pertenece al usuario.
        Se intenta resolver con atributos comunes: user / user_id / reader.user_id
    """
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return can_read_library(request.user)
        return bool(getattr(request.user, "is_authenticated", False))

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return can_read_library(request.user)

        if getattr(request.user, "is_staff", False):
            return True

        uid = getattr(request.user, "id", None)

        if hasattr(obj, "user_id") and obj.user_id is not None:
            return obj.user_id == uid
        if hasattr(obj, "user") and getattr(obj.user, "id", None) is not None:
            return obj.user.id == uid

        reader = getattr(obj, "reader", None)
        if reader is not None and getattr(reader, "user_id", None) is not None:
            return reader.user_id == uid

        if hasattr(obj, "reader_id") and getattr(obj, "reader_id", None) and uid:
            try:
                r_user_id = Reader.objects.only("user_id").get(pk=obj.reader_id).user_id
                return r_user_id == uid
            except Reader.DoesNotExist:
                return False

        return False


class LoanObjectPermission(BasePermission):
    """
    Permisos a nivel de objeto para préstamos:
      - Lectura: según can_read_library
      - Escritura: staff de préstamos (can_manage_loans) o el dueño del préstamo (reader.user_id == request.user.id)
    """
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return can_read_library(request.user)
        return bool(getattr(request.user, "is_authenticated", False))

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return can_read_library(request.user)

        if can_manage_loans(request.user):
            return True

        reader = getattr(obj, "reader", None)
        if reader is not None and getattr(reader, "user_id", None) is not None:
            return reader.user_id == getattr(request.user, "id", None)

        if hasattr(obj, "reader_id") and getattr(obj, "reader_id", None):
            try:
                r_user_id = Reader.objects.only("user_id").get(pk=obj.reader_id).user_id
                return r_user_id == getattr(request.user, "id", None)
            except Reader.DoesNotExist:
                return False

        return False
