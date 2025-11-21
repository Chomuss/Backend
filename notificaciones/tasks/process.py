from __future__ import annotations

import logging
from typing import Optional

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from ..models.domain import Notification
from ..services import commands as cmd

logger = logging.getLogger(__name__)


def _base_queryset(now):
    return (
        Notification.objects
        .filter(is_deleted=False)
        .filter(Q(scheduled_at__isnull=True) | Q(scheduled_at__lte=now))
        .filter(status__in=["QUEUED", "RETRY"])
        .order_by("scheduled_at", "id")
    )


def process_outbox_batch(*, limit: int = 50, channel: Optional[str] = None) -> dict:
    """
    Toma hasta 'limit' notificaciones pendientes (opcionalmente por canal) y las despacha.
    Usa select_for_update(skip_locked=True) para evitar carreras si se ejecuta en paralelo.
    """
    now = timezone.now()
    qs = _base_queryset(now)
    if channel:
        qs = qs.filter(channel=channel)

    processed = 0
    sent = 0
    failed = 0

    with transaction.atomic():
        batch = (
            qs.select_for_update(skip_locked=True)
            .select_related("endpoint", "template", "topic")
            [:limit]
        )

        ids = [n.id for n in batch]
        for n in batch:
            processed += 1
            n.mark_processing()

    for nid in ids:
        try:
            res = cmd.dispatch_notification(notification_id=nid)
            if not res.ok:
                failed += 1
            else:
                sent += 1
        except Exception as exc: 
            logger.exception("Error despachando notificación %s: %s", nid, exc)
            failed += 1

    return {"processed": processed, "sent": sent, "failed": failed}


def requeue_stuck(*, older_than_minutes: int = 10) -> int:
    """
    Reencola notificaciones que quedaron en PROCESSING por demasiado tiempo.
    """
    limit_ts = timezone.now() - timezone.timedelta(minutes=older_than_minutes)
    stuck = (
        Notification.objects
        .filter(status="PROCESSING", updated_at__lt=limit_ts, is_deleted=False)
    )
    return stuck.update(status="RETRY")
