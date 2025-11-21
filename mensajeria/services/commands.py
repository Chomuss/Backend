from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha1
from typing import Any, Iterable, Optional

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils.timezone import now

from ..models.domain import (
    Contact,
    MessageTemplate,
    OutboxMessage,
    MessageAttachment,
    DeliveryLog,
    InboxMessage,
    BroadcastCampaign,
)
from .validators import (
    validate_channel,
    validate_recipient_for_channel,
    validate_content_for_channel,
    validate_schedule_datetime,
    validate_attachment,
    DEDUP_HORIZON_MINUTES,
)


@dataclass
class CommandResult:
    ok: bool
    data: Any | None = None
    detail: str | None = None
    code: str | None = None


# ======================================================
# Helpers
# ======================================================
def _dedup_key(*, channel: str, to_email: str, to_phone: str, subject: str, body: str, template_id: int | None, template_ctx: dict) -> str:
    """
    Crea una clave de deduplicación estable a partir del destino + contenido.
    """
    payload = f"{channel}|{to_email}|{to_phone}|{subject}|{body}|{template_id}|{sorted(template_ctx.items())}"
    return sha1(payload.encode("utf-8")).hexdigest()


def _within_dedup_window(dedup_key: str) -> bool:
    horizon = now() - settings.timedelta(minutes=DEDUP_HORIZON_MINUTES) if hasattr(settings, "timedelta") else now()  # fallback
    from datetime import timedelta as _td
    horizon = now() - _td(minutes=DEDUP_HORIZON_MINUTES)
    return OutboxMessage.objects.filter(dedup_key=dedup_key, created_at__gte=horizon).exists()


def _resolve_ct_and_id(related_obj: Any | None) -> tuple[ContentType | None, int | None]:
    if not related_obj:
        return None, None
    try:
        return ContentType.objects.get_for_model(related_obj), int(getattr(related_obj, "pk", None))
    except Exception:
        return None, None


# ======================================================
# Contacts
# ======================================================
def get_or_create_contact(*, email: str = "", phone: str = "", name: str = "", user_id: int | None = None) -> Contact:
    """
    Lógica simple para mantener unicidad razonable por email/phone.
    """
    q = Q()
    if email:
        q |= Q(email__iexact=email)
    if phone:
        q |= Q(phone=phone)
    c = Contact.objects.filter(q).first()
    if c:
        return c
    c = Contact(name=(name or email or phone or "Contacto"), email=email or "", phone=phone or "", user_id=user_id)
    c.full_clean()
    c.save()
    return c


# ======================================================
# Templates
# ======================================================
def create_template(*, code: str, name: str, channel: str, body: str, subject: str = "", locale: str = "", meta: dict | None = None) -> CommandResult:
    try:
        validate_channel(channel)
        tpl = MessageTemplate(
            code=code, name=name, channel=channel, body=body, subject=subject, locale=locale or "", meta=meta or {}
        )
        tpl.full_clean()
        tpl.save()
        return CommandResult(ok=True, data=tpl)
    except ValidationError as e:
        return CommandResult(ok=False, detail=str(e))


# ======================================================
# Outbox creation / bulk
# ======================================================
@transaction.atomic
def create_outbox_message(
    *,
    channel: str,
    subject: str = "",
    body: str = "",
    template_id: int | None = None,
    template_context: dict | None = None,
    to_contact_id: int | None = None,
    to_email: str = "",
    to_phone: str = "",
    priority: str = "NORMAL",
    scheduled_at=None,
    created_by_id: int | None = None,
    related_object: Any | None = None,
    campaign_id: int | None = None,
    deduplicate: bool = True,
) -> CommandResult:
    try:
        validate_channel(channel)
        contact = Contact.objects.filter(id=to_contact_id).first() if to_contact_id else None
        validate_recipient_for_channel(
            channel=channel,
            to_email=to_email,
            to_phone=to_phone,
            contact_email=(contact.email if contact else ""),
            contact_phone=(contact.phone if contact else ""),
        )
        validate_content_for_channel(channel=channel, subject=subject, body=body, has_template=bool(template_id))
        validate_schedule_datetime(scheduled_at=scheduled_at)

        tpl = MessageTemplate.objects.filter(id=template_id).first() if template_id else None
        tpl_ctx = template_context or {}

        dedup = _dedup_key(
            channel=channel,
            to_email=to_email or (contact.email if contact else ""),
            to_phone=to_phone or (contact.phone if contact else ""),
            subject=subject,
            body=body,
            template_id=tpl.id if tpl else None,
            template_ctx=tpl_ctx,
        )
        if deduplicate and _within_dedup_window(dedup):
            return CommandResult(ok=True, code="DEDUP_SKIPPED", data=None, detail="Mensaje duplicado dentro de la ventana de deduplicación.")

        ct, rid = _resolve_ct_and_id(related_object)

        msg = OutboxMessage(
            channel=channel,
            status="PENDING" if not scheduled_at else "SCHEDULED",
            priority=priority,
            to_contact_id=to_contact_id,
            to_email=to_email or "",
            to_phone=to_phone or "",
            subject=subject or (tpl.subject if tpl else ""),
            body=body or (tpl.body if tpl else ""),
            template=tpl,
            template_context=tpl_ctx,
            scheduled_at=scheduled_at,
            created_by_id=created_by_id,
            related_ct=ct,
            related_id=rid,
            campaign_id=campaign_id,
            dedup_key=dedup,
        )
        msg.full_clean()
        msg.save()
        return CommandResult(ok=True, data=msg)
    except ValidationError as e:
        return CommandResult(ok=False, detail=str(e))


@transaction.atomic
def add_attachment(*, message_id: int, file_obj, title: str = "", uploaded_by_id: int | None = None) -> CommandResult:
    try:
        validate_attachment(file_obj)
        msg = OutboxMessage.objects.get(id=message_id)
        att = MessageAttachment(
            message=msg,
            title=title or getattr(file_obj, "name", "")[:140],
            file=file_obj,
            content_type=getattr(file_obj, "content_type", "") or "",
            size=int(getattr(file_obj, "size", 0) or 0),
            uploaded_by_id=uploaded_by_id,
        )
        att.full_clean()
        att.save()
        return CommandResult(ok=True, data=att)
    except (OutboxMessage.DoesNotExist, ValidationError) as e:
        return CommandResult(ok=False, detail=str(e))


@transaction.atomic
def bulk_enqueue_for_contacts(
    *,
    contacts: Iterable[Contact],
    channel: str,
    subject: str = "",
    body: str = "",
    template_id: int | None = None,
    template_context: dict | None = None,
    priority: str = "NORMAL",
    scheduled_at=None,
    created_by_id: int | None = None,
    campaign_id: int | None = None,
    deduplicate: bool = True,
) -> CommandResult:
    """
    Crea muchos mensajes. Retorna (created_ids, skipped_count).
    """
    created_ids: list[int] = []
    skipped = 0
    for c in contacts:
        res = create_outbox_message(
            channel=channel,
            subject=subject,
            body=body,
            template_id=template_id,
            template_context=template_context,
            to_contact_id=c.id,
            priority=priority,
            scheduled_at=scheduled_at,
            created_by_id=created_by_id,
            campaign_id=campaign_id,
            deduplicate=deduplicate,
        )
        if res.ok and res.data:
            created_ids.append(res.data.id)
        elif res.code == "DEDUP_SKIPPED":
            skipped += 1
        else:
            skipped += 1
    return CommandResult(ok=True, data={"created_ids": created_ids, "skipped": skipped})


# ======================================================
# Worker support
# ======================================================
@transaction.atomic
def claim_due_messages(*, channel: Optional[str] = None, limit: int = 25) -> list[OutboxMessage]:
    """
    Selecciona mensajes 'debidos' y los marca como SENDING de forma segura para procesamiento concurrente.
    """
    candidates = list(OutboxMessage.objects.pickup_batch(channel=channel, limit=limit).values_list("id", flat=True))
    claimed: list[OutboxMessage] = []
    for mid in candidates:
        updated = (
            OutboxMessage.objects
            .filter(id=mid, status__in=["PENDING", "SCHEDULED", "FAILED"])
            .update(status="SENDING", updated_at=now())
        )
        if updated:
            claimed.append(OutboxMessage.objects.get(id=mid))
    return claimed


@transaction.atomic
def mark_sent(*, message_id: int, provider_message_id: str | None = None, log_payload: dict | None = None) -> CommandResult:
    try:
        msg = OutboxMessage.objects.get(id=message_id)
        msg.mark_sent(provider_message_id)
        if log_payload is not None:
            DeliveryLog.objects.create(message=msg, attempt_no=msg.retries + 1, provider=log_payload.get("provider", ""), status="SENT", request_payload=log_payload.get("request", {}), response_payload=log_payload.get("response", {}), duration_ms=int(log_payload.get("duration_ms", 0)))
        return CommandResult(ok=True, data=msg)
    except OutboxMessage.DoesNotExist as e:
        return CommandResult(ok=False, detail=str(e))


@transaction.atomic
def mark_failed(*, message_id: int, error: str, log_payload: dict | None = None) -> CommandResult:
    try:
        msg = OutboxMessage.objects.get(id=message_id)
        msg.mark_failed(error=error)
        DeliveryLog.objects.create(
            message=msg,
            attempt_no=msg.retries,
            provider=(log_payload or {}).get("provider", ""),
            status="FAILED",
            request_payload=(log_payload or {}).get("request", {}),
            response_payload=(log_payload or {}).get("response", {}),
            error_code=(log_payload or {}).get("error_code", ""),
            error_message=error[:2000],
            duration_ms=int((log_payload or {}).get("duration_ms", 0)),
        )
        return CommandResult(ok=True, data=msg)
    except OutboxMessage.DoesNotExist as e:
        return CommandResult(ok=False, detail=str(e))


# ======================================================
# Campaigns
# ======================================================
@transaction.atomic
def create_campaign(*, name: str, channel: str, created_by_id: int, template_id: int | None = None, filters: dict | None = None, scheduled_at=None) -> CommandResult:
    try:
        validate_channel(channel)
        camp = BroadcastCampaign(
            name=name, channel=channel, status="DRAFT" if not scheduled_at else "SCHEDULED",
            template_id=template_id, filters=filters or {}, scheduled_at=scheduled_at, created_by_id=created_by_id
        )
        camp.full_clean()
        camp.save()
        return CommandResult(ok=True, data=camp)
    except ValidationError as e:
        return CommandResult(ok=False, detail=str(e))


@transaction.atomic
def campaign_enqueue_contacts(*, campaign_id: int, contacts: Iterable[Contact], template_context: dict | None = None) -> CommandResult:
    try:
        camp = BroadcastCampaign.objects.get(id=campaign_id)
    except BroadcastCampaign.DoesNotExist as e:
        return CommandResult(ok=False, detail=str(e))

    res = bulk_enqueue_for_contacts(
        contacts=contacts,
        channel=camp.channel,
        template_id=camp.template_id,
        template_context=template_context or {},
        scheduled_at=camp.scheduled_at,
        campaign_id=camp.id,
    )
    if res.ok:
        created = res.data["created_ids"]
        camp.total_targets = len(created) + int(camp.total_targets or 0)
        camp.save(update_fields=["total_targets", "updated_at"])
    return res


# ======================================================
# Inbox ingest (webhooks / respuestas)
# ======================================================
@transaction.atomic
def ingest_inbox(
    *,
    channel: str,
    sender: str,
    recipient: str,
    subject: str = "",
    body: str = "",
    received_at=None,
    in_reply_to_provider_id: str | None = None,
    related_object: Any | None = None,
) -> CommandResult:
    try:
        validate_channel(channel)
        reply_to: OutboxMessage | None = None
        if in_reply_to_provider_id:
            reply_to = OutboxMessage.objects.filter(provider_message_id=in_reply_to_provider_id).first()
        ct, rid = (None, None)
        if related_object:
            from django.contrib.contenttypes.models import ContentType
            ct = ContentType.objects.get_for_model(related_object)
            rid = getattr(related_object, "pk", None)

        inbox = InboxMessage.objects.create(
            direction="IN",
            channel=channel,
            external_id="",
            sender=sender,
            recipient=recipient,
            subject=subject[:140],
            body=body,
            received_at=received_at or now(),
            in_reply_to=reply_to,
            related_ct=ct,
            related_id=rid,
        )
        return CommandResult(ok=True, data=inbox)
    except ValidationError as e:
        return CommandResult(ok=False, detail=str(e))
