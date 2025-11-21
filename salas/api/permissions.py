from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..policies import (
    can_manage_spaces,
    can_book_space,
    can_approve_booking,
    can_log_occupancy,
)


class IsSpaceManager(BasePermission):
    """Para administrar espacios, layouts, equipamiento, cierres."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return can_manage_spaces(getattr(request, "user", None))


class CanBookSpace(BasePermission):
    """Para crear/editar reservas (no confirmarlas)."""

    def has_permission(self, request, view):
        if request.method not in SAFE_METHODS and request.method != "GET":
            return True 
        return True

    def has_object_permission(self, request, view, obj):
        return can_book_space(getattr(request, "user", None), getattr(obj, "space", None))


class CanApproveBooking(BasePermission):
    """Para confirmar/cancelar/completar reservas."""

    def has_object_permission(self, request, view, obj):
        return can_approve_booking(getattr(request, "user", None), obj)


class CanLogOccupancy(BasePermission):
    """Para registrar ocupación."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return can_log_occupancy(getattr(request, "user", None))
