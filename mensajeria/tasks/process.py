from __future__ import annotations

import logging
from typing import List

from django.db import transaction
from django.utils import timezone

from ..models.domain import OutboxMessage

logger = logging.getLogger(__name__)


def _pick_due_outbox(batch_size: int = 100) -> List[OutboxMessage]:
    """
    Selecciona mensajes PENDING|SCHEDULED cuyo scheduled_at sea None o ya vencido.
    Marca como PROCESSING para reservarlos (lock suave).
    """
    now = timezone.now()
    qs = (
        OutboxMessage.objects
        .select_for_update(skip_locked=True)
        .filter(status__in=["PENDING", "SCHEDULED"])
        .filter(scheduled_at__isnull=True) | OutboxMessage.objects
        .select_for_update(skip_locked=True)
        .filter(status__in=["PENDING", "SCHEDULED"], scheduled_at__lte=now)
    )
    # Orden estable: primero más antiguos/vencidos
    qs = qs.order_by("scheduled_at", "created_at", "id")[:batch_size]

    picked: List[OutboxMessage] = []
    for msg in qs:
        msg.status = "PROCESSING"
        msg.processing_started_at = now if hasattr(msg, "processing_started_at") else None
        save_fields = ["status"]
        if hasattr(msg, "processing_started_at"):
            save_fields.append("processing_started_at")
        msg.save(update_fields=save_fields)
        picked.append(msg)
    return picked


def _deliver(msg: OutboxMessage) -> OutboxMessage:
    """
    Entrega 'naive' (mock/provider-agnostic):
      - Marca SENT y setea sent_at + provider_message_id simulado.
      - En caso de excepción, marca FAILED y error_message.
    Si tienes adaptadores reales, reemplaza esta función por una integración.
    """
    try:
        provider_id = f"sim-{msg.id}-{int(timezone.now().timestamp())}"
        msg.provider_message_id = provider_id if hasattr(msg, "provider_message_id") else getattr(msg, "provider_id", None)
        msg.status = "SENT"
        if hasattr(msg, "sent_at"):
            msg.sent_at = timezone.now()
        fields = ["status"]
        if hasattr(msg, "provider_message_id"):
            fields.append("provider_message_id")
        if hasattr(msg, "sent_at"):
            fields.append("sent_at")
        msg.save(update_fields=fields)
        logger.info("[mensajeria] SENT #%s channel=%s to=%s", msg.id, getattr(msg, "channel", "?"), getattr(msg, "to_email", None) or getattr(msg, "to_phone", None))
    except Exception as e:
        msg.status = "FAILED"
        if hasattr(msg, "error_message"):
            msg.error_message = str(e)[:500]
        fields = ["status"]
        if hasattr(msg, "error_message"):
            fields.append("error_message")
        msg.save(update_fields=fields)
        logger.exception("[mensajeria] FAILED #%s: %s", msg.id, e)
    return msg


def worker_run_once(batch_size: int = 100) -> int:
    """
    Un ciclo de procesamiento:
      1) pick_due_outbox con SELECT ... SKIP LOCKED
      2) enviar uno a uno
    Retorna cuántos envíos terminó (SENT o FAILED).
    """
    with transaction.atomic():
        picked = _pick_due_outbox(batch_size=batch_size)

    done = 0
    for msg in picked:
        _deliver(msg)
        done += 1
    return done
