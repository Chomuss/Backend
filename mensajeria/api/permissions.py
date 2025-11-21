from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..models.domain import (
    OutboxMessage,
    BroadcastCampaign,
)

User = get_user_model()


def _is_staffish(user: Any) -> bool:
    return bool(getattr(user, "is_staff", False) or getattr(user, "is_superuser", False))


class IsAuthenticatedOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(getattr(request.user, "is_authenticated", False))
        return bool(getattr(request.user, "is_authenticated", False))


class OutboxAccessPermission(BasePermission):
    """
    Lectura: autenticados; detalle permitido si eres staff o creador.
    Escritura/mutación: staff o creador.
    """

    def has_permission(self, request, view):
        return bool(getattr(request.user, "is_authenticated", False))

    def has_object_permission(self, request, view, obj: OutboxMessage):
        if _is_staffish(request.user):
            return True
        uid = getattr(request.user, "id", None)
        if uid is None:
            return False
        return obj.created_by_id == uid


class CampaignAccessPermission(BasePermission):
    """
    Lectura: autenticados.
    Mutaciones: staff o creador de la campaña.
    """

    def has_permission(self, request, view):
        return bool(getattr(request.user, "is_authenticated", False))

    def has_object_permission(self, request, view, obj: BroadcastCampaign):
        if _is_staffish(request.user):
            return True
        uid = getattr(request.user, "id", None)
        return obj.created_by_id == uid


class TemplateWritePermission(BasePermission):
    """
    Solo staff puede crear/editar plantillas.
    """

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(getattr(request.user, "is_authenticated", False))
        return _is_staffish(request.user)


class ContactAccessPermission(BasePermission):
    """
    Lectura: autenticados. Escritura: autenticados (o ajusta a staff si lo prefieres).
    """

    def has_permission(self, request, view):
        return bool(getattr(request.user, "is_authenticated", False))
