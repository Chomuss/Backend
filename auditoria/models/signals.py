from __future__ import annotations

import logging
from datetime import date

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from domain import AuditEvent, AuditDailyStat

logger = logging.getLogger(__name__)


@receiver(post_save, sender=AuditEvent)
def _audit_event_post_save(sender, instance: AuditEvent, created: bool, **kwargs):
    """
    1) Asegura actor_username/actor_email si hay FK actor.
    2) Actualiza/agrega el conteo diario en AuditDailyStat.
    """
    # 1) Completar actor_username/email si no están
    try:
        if instance.actor_id and (not instance.actor_username or not instance.actor_email):
            actor = instance.actor  # puede lanzar si no existe relación
            changed = False
            if actor:
                if not instance.actor_username:
                    instance.actor_username = getattr(actor, "username", "") or ""
                    changed = True
                if not instance.actor_email:
                    instance.actor_email = getattr(actor, "email", "") or ""
                    changed = True
                if changed:
                    instance.save(update_fields=["actor_username", "actor_email", "updated_at"])
    except Exception as e:
        logger.warning("AUDIT: no se pudo completar actor_username/email: %s", e)

    # 2) Actualizar métrica diaria (conteo)
    try:
        occurred = instance.occurred_at.date()
    except Exception:
        occurred = date.today()

    def _update_stats():
        with transaction.atomic():
            stat, _ = AuditDailyStat.objects.select_for_update().get_or_create(
                date=occurred, app=instance.app, verb=instance.verb, outcome=instance.outcome,
                defaults={"count": 0},
            )
            stat.count = (stat.count or 0) + 1
            stat.save(update_fields=["count", "updated_at"])

    transaction.on_commit(_update_stats)
