from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..models.domain import (
    Observation,
    ObservationAttachment,
    FollowUp,
    Action,
    Referral,
    RiskSnapshot,
)
from ..policies import can_view_observation, can_edit_observation, is_staffish

User = get_user_model()


class IsAuthenticatedOrReadOnly(BasePermission):
    """
    Lectura: cualquiera autenticado
    Escritura: sólo autenticados
    """
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(getattr(request.user, "is_authenticated", False))
        return bool(getattr(request.user, "is_authenticated", False))


class ObservationAccessPermission(BasePermission):
    """
    Permisos por objeto basados en políticas de dominio:
      - SAFE_METHODS: require can_view_observation
      - Mutaciones: require can_edit_observation
    Para objetos relacionados (FollowUp, Action, Attachment, Referral),
    se resuelve su Observation padre y se aplican las mismas reglas.
    Para RiskSnapshot: sólo staff (datos sensibles).
    """

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(getattr(request.user, "is_authenticated", False))
        return bool(getattr(request.user, "is_authenticated", False))

    def has_object_permission(self, request, view, obj):
        if isinstance(obj, RiskSnapshot):
            return is_staffish(request.user)

        obs = _get_observation_from(obj)
        if obs is None:
            if request.method in SAFE_METHODS:
                return bool(getattr(request.user, "is_authenticated", False))
            return is_staffish(request.user)

        if request.method in SAFE_METHODS:
            return can_view_observation(request.user, obs)
        return can_edit_observation(request.user, obs)


class IsStaffOrOwnerAssigneeWatcher(BasePermission):
    """
    Útil para endpoints que no usan object permission hook del ViewSet.
    Permite si el usuario es staff, autor, coautor, asignado o watcher.
    """

    def has_object_permission(self, request, view, obj):
        if is_staffish(request.user):
            return True
        obs = _get_observation_from(obj)
        if not obs:
            return False
        uid = getattr(request.user, "id", None)
        if uid is None:
            return False
        return (
            obs.author_id == uid
            or obs.coauthor_id == uid
            or obs.assigned_to_id == uid
            or obs.watchers.filter(id=uid).exists()
        )
