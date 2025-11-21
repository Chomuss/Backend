from __future__ import annotations

from typing import Any

from .models.domain import Notification, ChannelConfig


def is_staffish(user: Any) -> bool:
    return bool(getattr(user, "is_staff", False) or getattr(user, "is_superuser", False))


# -------- Notificaciones --------
def can_view_notification(user: Any, notif: Notification) -> bool:
    if is_staffish(user):
        return True
    uid = getattr(user, "id", None)
    return uid is not None and notif.user_id == uid


def can_edit_notification(user: Any, notif: Notification) -> bool:
    """
    Editar/cancelar solo staff; eventualmente puedes abrir a dueños si status lo permite.
    """
    if not is_staffish(user):
        return False
    return notif.status in {"DRAFT", "QUEUED", "FAILED"} 


def can_trigger_send(user: Any, notif: Notification) -> bool:
    return is_staffish(user) and notif.status in {"QUEUED", "FAILED"}


# -------- Canales --------
def can_manage_channels(user: Any, channel: ChannelConfig | None = None) -> bool:
    return is_staffish(user)
