from __future__ import annotations

from typing import Any

from .models.domain import OutboxMessage, BroadcastCampaign, MessageTemplate


# ======================================================
# Helpers de identidad
# ======================================================
def is_staffish(user: Any) -> bool:
    return bool(getattr(user, "is_staff", False) or getattr(user, "is_superuser", False))


def is_authenticated(user: Any) -> bool:
    return bool(getattr(user, "is_authenticated", False))


# ======================================================
# Políticas de edición / lectura
# ======================================================
_EDITABLE_MSG_STATUSES = {"PENDING", "SCHEDULED", "FAILED", "CANCELLED"}  
_MUTABLE_BEFORE_SEND = {"PENDING", "SCHEDULED"}

_EDITABLE_CAMPAIGN_STATUSES = {"DRAFT", "SCHEDULED", "PAUSED"}


def can_view_outbox(user: Any, msg: OutboxMessage) -> bool:
    """
    Lectura: staff o creador del mensaje.
    """
    if is_staffish(user):
        return True
    uid = getattr(user, "id", None)
    return uid is not None and msg.created_by_id == uid


def can_edit_outbox(user: Any, msg: OutboxMessage) -> bool:
    """
    Mutaciones generales: staff o creador + estado editable.
    """
    if not can_view_outbox(user, msg):
        return False
    return msg.status in _EDITABLE_MSG_STATUSES


def can_mark_sent(user: Any, msg: OutboxMessage) -> bool:
    """
    Transición a SENT: staff o creador + no estar ya SENT.
    """
    if not can_view_outbox(user, msg):
        return False
    return msg.status in _MUTABLE_BEFORE_SEND


def can_mark_failed(user: Any, msg: OutboxMessage) -> bool:
    """
    Marcar fallo: staff o creador + no estar SENT.
    """
    if not can_view_outbox(user, msg):
        return False
    return msg.status != "SENT"


def can_add_attachments(user: Any, msg: OutboxMessage) -> bool:
    """
    Adjuntar archivos: staff o creador + no SENT/PROCESSING.
    """
    if not can_view_outbox(user, msg):
        return False
    return msg.status in _MUTABLE_BEFORE_SEND or msg.status == "FAILED"


def can_manage_templates(user: Any, template: MessageTemplate | None = None) -> bool:
    """
    Plantillas: solo staff para crear/editar.
    """
    return is_staffish(user)


def can_view_campaign(user: Any, campaign: BroadcastCampaign) -> bool:
    """
    Lectura de campañas: staff o creador.
    """
    if is_staffish(user):
        return True
    uid = getattr(user, "id", None)
    return uid is not None and campaign.created_by_id == uid


def can_edit_campaign(user: Any, campaign: BroadcastCampaign) -> bool:
    """
    Mutaciones: staff o creador + estado editable.
    """
    if not can_view_campaign(user, campaign):
        return False
    return campaign.status in _EDITABLE_CAMPAIGN_STATUSES


def can_enqueue_campaign(user: Any, campaign: BroadcastCampaign) -> bool:
    """
    Encolar contactos en campaña: staff o creador + DRAFT|SCHEDULED|PAUSED.
    """
    return can_edit_campaign(user, campaign)
