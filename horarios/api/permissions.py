from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..models.domain import Room, BlockDefinition, TimetableEntry, TimetableException
from ..policies import (
    can_view_room, can_edit_room,
    can_view_block, can_edit_block,
    can_view_entry, can_edit_entry,
    can_apply_exception,
)


class IsAuthenticatedOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(getattr(request.user, "is_authenticated", False))
        return bool(getattr(request.user, "is_authenticated", False))


class RoomPermission(BasePermission):
    def has_object_permission(self, request, view, obj: Room):
        if request.method in SAFE_METHODS:
            return can_view_room(request.user, obj)
        return can_edit_room(request.user, obj)


class BlockPermission(BasePermission):
    def has_object_permission(self, request, view, obj: BlockDefinition):
        if request.method in SAFE_METHODS:
            return can_view_block(request.user, obj)
        return can_edit_block(request.user, obj)


class TimetablePermission(BasePermission):
    def has_object_permission(self, request, view, obj: TimetableEntry):
        if request.method in SAFE_METHODS:
            return can_view_entry(request.user, obj)
        return can_edit_entry(request.user, obj)


class ExceptionPermission(BasePermission):
    def has_object_permission(self, request, view, obj: TimetableException):
        if request.method in SAFE_METHODS:
            return can_view_entry(request.user, obj.timetable)
        return can_apply_exception(request.user, obj)
