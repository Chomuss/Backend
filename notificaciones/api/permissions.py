from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..models.domain import Notification, ChannelConfig
from ..policies import (
    is_staffish,
    can_view_notification,
    can_edit_notification,
    can_manage_channels,
)


class IsAuthenticatedOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(getattr(request.user, "is_authenticated", False))
        return bool(getattr(request.user, "is_authenticated", False))


class NotificationAccessPermission(BasePermission):
    """
    Lectura: dueño o staff.
    Mutaciones: staff (según política).
    """

    def has_object_permission(self, request, view, obj):
        if isinstance(obj, Notification):
            if request.method in SAFE_METHODS:
                return can_view_notification(request.user, obj)
            return can_edit_notification(request.user, obj)
        if isinstance(obj, ChannelConfig):
            return can_manage_channels(request.user, obj)
        return is_staffish(request.user)


class StaffOnly(BasePermission):
    def has_permission(self, request, view):
        return is_staffish(request.user)

    def has_object_permission(self, request, view, obj):
        return is_staffish(request.user)
