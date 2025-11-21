from __future__ import annotations

from typing import Any

from django.core.exceptions import PermissionDenied

from .models.domain import Observation


# ======================================================
# Helpers base
# ======================================================
def is_staffish(user: Any) -> bool:
    return bool(getattr(user, "is_staff", False) or getattr(user, "is_superuser", False))


def _is_participant(user: Any, obs: Observation) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    uid = getattr(user, "id", None)
    if uid is None:
        return False
    return (
        obs.author_id == uid
        or obs.coauthor_id == uid
        or obs.assigned_to_id == uid
        or obs.watchers.filter(id=uid).exists()
    )


# ======================================================
# Políticas de lectura / escritura
# ======================================================
def can_view_observation(user: Any, obs: Observation) -> bool:
    """
    - Staff/Administración: siempre
    - Participantes (autor, coautor, asignado, watcher): siempre
    - Otros:
        * visibilidad 'EQUIPO_CURSO' → visible
        * visibilidad 'INTERNAL'   → solo staff/participantes
    - Si es 'sensitive': restringimos a staff/participantes
    """
    if is_staffish(user):
        return True
    if _is_participant(user, obs):
        return True

    if obs.sensitive:
        return False

    if obs.visibility_scope == "EQUIPO_CURSO":
        return True

    return False


def can_edit_observation(user: Any, obs: Observation) -> bool:
    """
    - Staff: siempre
    - Participantes: si la observación no está cerrada
    """
    if is_staffish(user):
        return True
    if _is_participant(user, obs) and obs.status in {"ABIERTA", "EN_GESTION"}:
        return True
    return False


def can_add_attachment(user: Any, obs: Observation) -> bool:
    return can_edit_observation(user, obs)


def can_manage_followup(user: Any, obs: Observation) -> bool:
    return can_edit_observation(user, obs)


def can_manage_action(user: Any, obs: Observation) -> bool:
    return can_edit_observation(user, obs)


# ======================================================
# Enforcers
# ======================================================
def require_view_permission(user: Any, obs: Observation):
    if not can_view_observation(user, obs):
        raise PermissionDenied("No tiene permiso para ver esta observación.")


def require_edit_permission(user: Any, obs: Observation):
    if not can_edit_observation(user, obs):
        raise PermissionDenied("No tiene permiso para modificar esta observación.")
