from __future__ import annotations

from datetime import datetime
from typing import Optional

from django.db.models import Count, Prefetch, Q
from django.utils.timezone import now

from .models.domain import (
    OutboxMessage,
    MessageAttachment,
    DeliveryLog,
    InboxMessage,
    BroadcastCampaign,
    Contact,
    MessageTemplate,
)


# ======================================================
# OUTBOX
# ======================================================
def get_outbox_detail(message_id: int) -> Optional[OutboxMessage]:
    return (
        OutboxMessage.objects.select_related("to_contact", "template", "campaign", "created_by")
        .prefetch_related(
            Prefetch("attachments", queryset=MessageAttachment.objects.order_by("-created_at")),
            Prefetch("logs", queryset=DeliveryLog.objects.order_by("-created_at")),
        )
        .filter(id=message_id)
        .first()
    )


def list_outbox(
    *,
    channel: Optional[str] = None,
    status: Optional[str] = None,
    to_email: Optional[str] = None,
    to_phone: Optional[str] = None,
    campaign_id: Optional[int] = None,
    created_from: Optional[datetime] = None,
    created_to: Optional[datetime] = None,
    search: Optional[str] = None,
):
    qs = OutboxMessage.objects.select_related("to_contact", "campaign", "template", "created_by")
    if channel:
        qs = qs.filter(channel=channel)
    if status:
        qs = qs.filter(status=status)
    if to_email:
        qs = qs.filter(Q(to_email__iexact=to_email) | Q(to_contact__email__iexact=to_email))
    if to_phone:
        qs = qs.filter(Q(to_phone=to_phone) | Q(to_contact__phone=to_phone))
    if campaign_id:
        qs = qs.filter(campaign_id=campaign_id)
    if created_from:
        qs = qs.filter(created_at__gte=created_from)
    if created_to:
        qs = qs.filter(created_at__lte=created_to)
    if search:
        qs = qs.filter(Q(subject__icontains=search) | Q(body__icontains=search))
    return qs.order_by("-created_at", "-id")


def list_due_for_worker(*, channel: Optional[str] = None, limit: int = 50):
    qs = OutboxMessage.objects.pickup_batch(channel=channel, limit=limit)
    return qs


# ======================================================
# INBOX
# ======================================================
def get_inbox_detail(pk: int) -> Optional[InboxMessage]:
    return (
        InboxMessage.objects.select_related("in_reply_to")
        .filter(id=pk)
        .first()
    )


def list_inbox(*, channel: Optional[str] = None, since: Optional[datetime] = None, search: Optional[str] = None):
    qs = InboxMessage.objects.select_related("in_reply_to")
    if channel:
        qs = qs.filter(channel=channel)
    if since:
        qs = qs.filter(received_at__gte=since)
    if search:
        qs = qs.filter(Q(subject__icontains=search) | Q(body__icontains=search) | Q(sender__icontains=search))
    return qs.order_by("-received_at", "-id")


# ======================================================
# CAMPAIGNS
# ======================================================
def get_campaign_detail(campaign_id: int) -> Optional[BroadcastCampaign]:
    return (
        BroadcastCampaign.objects.select_related("template", "created_by")
        .annotate(messages_total=Count("messages"))
        .filter(id=campaign_id)
        .first()
    )


def list_campaigns(*, status: Optional[str] = None, scheduled_only: bool = False):
    qs = BroadcastCampaign.objects.select_related("template", "created_by")
    if status:
        qs = qs.filter(status=status)
    if scheduled_only:
        qs = qs.filter(status="SCHEDULED", scheduled_at__gte=now())
    return qs.order_by("-created_at")


# ======================================================
# CONTACTS / TEMPLATES
# ======================================================
def search_contacts(*, q: Optional[str] = None):
    qs = Contact.objects.all()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(email__icontains=q) | Q(phone__icontains=q))
    return qs.order_by("name")

def get_template(code: str, *, version: Optional[int] = None) -> Optional[MessageTemplate]:
    qs = MessageTemplate.objects.filter(code=code, active=True)
    if version:
        qs = qs.filter(version=version)
    return qs.order_by("-version").first()
