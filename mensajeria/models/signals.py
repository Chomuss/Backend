from __future__ import annotations

import logging
from typing import Optional

from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from .domain import Contact, OutboxMessage, InboxMessage, BroadcastCampaign

logger = logging.getLogger(__name__)


def _touch_campaign_counters(campaign: BroadcastCampaign | None, *, sent: int = 0, failed: int = 0):
    """
    Incrementa contadores de campaña si existen dichos campos.
    No rompe si el modelo no expone estos atributos.
    """
    if not campaign:
        return
    fields = []
    if hasattr(campaign, "sent_count") and sent:
        campaign.sent_count = (campaign.sent_count or 0) + sent
        fields.append("sent_count")
    if hasattr(campaign, "failed_count") and failed:
        campaign.failed_count = (campaign.failed_count or 0) + failed
        fields.append("failed_count")
    if hasattr(campaign, "last_run_at"):
        campaign.last_run_at = timezone.now()
        fields.append("last_run_at")
    if fields:
        campaign.save(update_fields=fields)


def _ensure_contact_from_inbox(msg: InboxMessage) -> Optional[Contact]:
    """
    Garantiza la existencia/asignación de Contact para un InboxMessage,
    usando email/phone si están disponibles.
    """
    if getattr(msg, "contact_id", None):
        return msg.contact

    email = getattr(msg, "from_email", None)
    phone = getattr(msg, "from_phone", None)

    c_obj: Optional[Contact] = None
    if email and hasattr(Contact, "email"):
        c_obj = Contact.objects.filter(email__iexact=email).first()
    if not c_obj and phone and hasattr(Contact, "phone"):
        c_obj = Contact.objects.filter(phone=phone).first()


    if not c_obj:
        kwargs = {}
        if email and hasattr(Contact, "email"):
            kwargs["email"] = email
        if phone and hasattr(Contact, "phone"):
            kwargs["phone"] = phone
        if not kwargs:
            return None
        c_obj = Contact.objects.create(**kwargs)

    try:
        msg.contact = c_obj 
        msg.save(update_fields=["contact"])
    except Exception:
        pass

    return c_obj


@receiver(post_save, sender=OutboxMessage)
def on_outbox_after_save(sender, instance: OutboxMessage, created: bool, **kwargs):
    """
    Reacciones típicas:
    - Si se marcó SENT: actualizar last_contacted_at del Contact y counters de campaña.
    - Si se marcó FAILED: counters de campaña.
    """
    status_val = getattr(instance, "status", "")
    # SENT
    if status_val == "SENT":
        try:
            contact_id = getattr(instance, "to_contact_id", None) or getattr(instance, "contact_id", None)
            if contact_id:
                contact = Contact.objects.filter(pk=contact_id).first()
                if contact and hasattr(contact, "last_contacted_at"):
                    contact.last_contacted_at = timezone.now()
                    contact.save(update_fields=["last_contacted_at"])
        except Exception as e:
            logger.warning("No se pudo actualizar last_contacted_at del contacto: %s", e)

        try:
            campaign = getattr(instance, "campaign", None)
            _touch_campaign_counters(campaign, sent=1)
        except Exception as e:
            logger.debug("No se pudieron actualizar contadores de campaña: %s", e)

    # FAILED
    elif status_val == "FAILED":
        try:
            campaign = getattr(instance, "campaign", None)
            _touch_campaign_counters(campaign, failed=1)
        except Exception:
            pass


@receiver(post_save, sender=InboxMessage)
def on_inbox_after_save(sender, instance: InboxMessage, created: bool, **kwargs):
    """
    - Asegurar Contact para el inbox (siempre que haya info).
    - Si existe last_inbound_at en Contact: actualizar.
    """
    try:
        c = _ensure_contact_from_inbox(instance)
        if c and hasattr(c, "last_inbound_at"):
            c.last_inbound_at = timezone.now()
            c.save(update_fields=["last_inbound_at"])
    except Exception as e:
        logger.debug("on_inbox_after_save: %s", e)
