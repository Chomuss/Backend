from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..policies import can_manage_core, can_read_core, can_view_secret_settings

class IsAuthenticatedOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return can_read_core(request.user)
        return bool(getattr(request.user, "is_authenticated", False))

class IsCoreAdmin(BasePermission):
    """Para mutaciones de Core."""
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return can_read_core(request.user)
        return can_manage_core(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return can_read_core(request.user)
        return can_manage_core(request.user)

class CanViewSecretSettingValue(BasePermission):
    """
    Útil si expones un endpoint específico para revelar `value` de settings con is_secret=True.
    """
    def has_permission(self, request, view):
        return can_view_secret_settings(request.user)

    def has_object_permission(self, request, view, obj):
        return can_view_secret_settings(request.user)
