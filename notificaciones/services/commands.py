from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping 
from datetime import datetime

from django.db import transaction
from django.db.models import Q
from django.utils import timezone


from ..models.domain import (
    NotificationTemplate,
    NotificationTopic,
    Subscription,
    ChannelEndpoint,
    Notification,
    NotificationAttachment,
    DeliveryAttempt,
)
from ..models.constraints import CHANNELS
from .validators import (
    validate_template_payload,
    validate_subscription_payload,
    validate_notification_payload,
    validate_endpoint_settings,
)
from .adapters.base import DeliveryResult
from .adapters.email import EmailAdapter
from .adapters.sms import SmsAdapter
from .adapters.push import PushAdapter


# -------------------------------
# Resultados estándar
# -------------------------------
@dataclass
class CommandResult:
    ok: bool
    data: Any = None
    detail: str = ""


def _ok(data: Any = None) -> CommandResult:
    return CommandResult(True, data=data, detail="")


def _fail(msg: str) -> CommandResult:
    return CommandResult(False, data=None, detail=str(msg or ""))


# -------------------------------
# Helpers internos
# -------------------------------
ADAPTERS_BY_CHANNEL = {
    "EMAIL": EmailAdapter,
    "SMS": SmsAdapter,
    "PUSH": PushAdapter,
}


def _pick_endpoint(channel: str) -> ChannelEndpoint | None:
    ep = (
        ChannelEndpoint.objects.filter(channel=channel, is_active=True, is_default=True)
        .order_by("id")
        .first()
    )
    if ep:
        return ep
    return (
        ChannelEndpoint.objects.filter(channel=channel, is_active=True)
        .order_by("id")
        .first()
    )


def _render_subject_body(tpl: NotificationTemplate | None, context: Mapping[str, Any] | None, fallback_subject: str | None) -> tuple[str, str]:
    """
    Render mínimo basado en str.format_map con dict que ignora claves faltantes.
    Evita dependencias externas (Jinja, etc.). 
    """
    class _Safe(dict):
        def __missing__(self, key):
            return "{" + key + "}"

    ctx = _Safe()
    ctx.update(tpl.defaults if tpl and tpl.defaults else {})
    ctx.update(context or {})

    subject = (tpl.subject if tpl else (fallback_subject or "")) or ""
    body = tpl.body if tpl else ""
    try:
        subject = subject.format_map(ctx)
        body = body.format_map(ctx)
    except Exception:
        pass
    return subject, body


# -------------------------------
# Plantillas / Tópicos / Subs
# -------------------------------
@transaction.atomic
def upsert_template(
    *, code: str, name: str, channel: str, locale: str = "es-CL", subject: str = "", body: str, is_active: bool = True
) -> CommandResult:
    v = validate_template_payload(code=code, name=name, channel=channel, locale=locale, body=body)
    if not v.ok:
        return _fail(v.detail)
    obj, created = NotificationTemplate.objects.get_or_create(
        code=code, locale=locale, version=1, defaults={"name": name, "channel": channel, "subject": subject, "body": body, "is_active": is_active}
    )
    if not created:
        obj.name = name
        obj.channel = channel
        obj.subject = subject
        obj.body = body
        obj.is_active = is_active
        obj.version += 1
        obj.save()
    return _ok(obj)


@transaction.atomic
def set_topic(*, slug: str, name: str, description: str = "", default_channel: str = "EMAIL", is_active: bool = True) -> CommandResult:
    if default_channel not in CHANNELS:
        return _fail("default_channel inválido.")
    topic, _ = NotificationTopic.objects.update_or_create(
        slug=slug,
        defaults={"name": name, "description": description, "default_channel": default_channel, "is_active": is_active},
    )
    return _ok(topic)


@transaction.atomic
def subscribe(
    *, channel: str, topic_slug: str, user_id: int | None = None, recipient: str | None = None, allowed: bool = True, reason: str = ""
) -> CommandResult:
    v = validate_subscription_payload(channel=channel, topic_slug=topic_slug, user_id=user_id, recipient=recipient)
    if not v.ok:
        return _fail(v.detail)
    topic = NotificationTopic.objects.filter(slug=topic_slug, is_active=True).first()
    if not topic:
        return _fail("Tópico no encontrado o inactivo.")
    sub = Subscription.objects.create(
        user_id=user_id, recipient=(recipient or ""), channel=channel, topic=topic, allowed=allowed, reason=reason
    )
    return _ok(sub)


# -------------------------------
# Endpoints
# -------------------------------
@transaction.atomic
def upsert_endpoint(
    *, channel: str, provider: str, name: str, is_active: bool = True, is_default: bool = False,
    rate_limit_per_minute: int = 0, daily_quota: int = 0, settings_json: Mapping[str, Any] | None = None
) -> CommandResult:
    v = validate_endpoint_settings(channel=channel, provider=provider, settings_json=settings_json)
    if not v.ok:
        return _fail(v.detail)
    ep, _ = ChannelEndpoint.objects.update_or_create(
        channel=channel, provider=provider, name=name,
        defaults={
            "is_active": is_active, "is_default": is_default,
            "rate_limit_per_minute": max(0, int(rate_limit_per_minute)),
            "daily_quota": max(0, int(daily_quota)),
            "settings_json": settings_json or {},
        }
    )
    if is_default:
        ChannelEndpoint.objects.filter(channel=channel).exclude(id=ep.id).update(is_default=False)
    return _ok(ep)


# -------------------------------
# Notificaciones (outbox)
# -------------------------------
@transaction.atomic
def enqueue(
    *,
    channel: str,
    recipient: str,
    context: Mapping[str, Any] | None = None,
    template_code: str | None = None,
    locale: str = "es-CL",
    subject: str | None = None,
    priority: str = "NORMAL",
    topic_slug: str | None = None,
    scheduled_at: datetime | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> CommandResult:
    v = validate_notification_payload(channel=channel, priority=priority, recipient=recipient, subject=subject)
    if not v.ok:
        return _fail(v.detail)

    tpl: NotificationTemplate | None = None
    if template_code:
        tpl = (
            NotificationTemplate.objects.filter(code=template_code, locale=locale, is_active=True)
            .order_by("-version")
            .first()
        )
        if not tpl:
            return _fail("Plantilla no encontrada o inactiva.")

    sub_ok = True
    if topic_slug:
        sub_ok = Subscription.objects.filter(
            topic__slug=topic_slug, channel=channel, allowed=True
        ).filter(Q(recipient=recipient) | Q(user__isnull=False)).exists()

    if not sub_ok:
        return _fail("El destinatario no está suscrito a este tópico/canal.")

    subject_final, body_final = _render_subject_body(tpl, context, subject)

    notif = Notification.objects.create(
        channel=channel,
        priority=priority,
        status="QUEUED",
        topic=NotificationTopic.objects.filter(slug=topic_slug).first() if topic_slug else None,
        template=tpl,
        subject=subject_final[:160] if subject_final else "",
        body=body_final or "",
        recipient=recipient,
        context=context or {},
        metadata=metadata or {},
        scheduled_at=scheduled_at,
    )
    return _ok(notif)


@transaction.atomic
def attach_file(*, notification_id: int, django_file, title: str = "", mime: str = "", size: int | None = None) -> CommandResult:
    notif = Notification.objects.filter(id=notification_id, is_deleted=False).first()
    if not notif:
        return _fail("Notificación no encontrada.")
    att = NotificationAttachment.objects.create(
        notification=notif,
        title=title,
        file=django_file,
        mime=mime or getattr(django_file, "content_type", "") or "",
        size=size if size is not None else (getattr(django_file, "size", 0) or 0),
    )
    return _ok(att)


@transaction.atomic
def cancel_notification(*, notification_id: int, reason: str = "") -> CommandResult:
    notif = Notification.objects.select_for_update().filter(id=notification_id, is_deleted=False).first()
    if not notif:
        return _fail("Notificación no encontrada.")
    if notif.status in {"SENT", "FAILED", "CANCELLED"}:
        return _fail("No se puede cancelar en este estado.")
    notif.cancel(reason=reason)
    return _ok(notif)


# -------------------------------
# Procesamiento del outbox
# -------------------------------
def _build_adapter(endpoint: ChannelEndpoint):
    klass = ADAPTERS_BY_CHANNEL.get(endpoint.channel)
    if not klass:
        klass = EmailAdapter
    return klass(endpoint)


@transaction.atomic
def process_one(*, now=None) -> CommandResult:
    """
    Toma una notificación en cola y la intenta enviar.
    Selecciona endpoint por canal; respeta scheduled_at.
    """
    now = now or timezone.now()
    notif = (
        Notification.objects.select_for_update(skip_locked=True)
        .filter(status__in=("QUEUED", "RETRY"), is_deleted=False)
        .filter(Q(scheduled_at__isnull=True) | Q(scheduled_at__lte=now))
        .order_by("priority", "id")
        .first()
    )
    if not notif:
        return _fail("No hay notificaciones pendientes.")

    endpoint = notif.endpoint or _pick_endpoint(notif.channel)
    if not endpoint:
        notif.mark_failed("No hay endpoint activo para este canal.", increment_retries=False)
        return _fail("Sin endpoint activo.")

    notif.mark_processing()
    adapter = _build_adapter(endpoint)
    result: DeliveryResult = adapter.deliver(notif)

    if result.ok:
        notif.mark_sent(metadata={"provider_message_id": result.provider_message_id})
        DeliveryAttempt.objects.create(
            notification=notif,
            provider=endpoint.provider,
            status="OK",
            provider_message_id=result.provider_message_id,
            response_code=result.response_code,
            response_body=result.response_body,
        )
        return _ok(notif)

    notif.mark_failed(result.detail or result.response_body or "Error de envío.")
    DeliveryAttempt.objects.create(
        notification=notif,
        provider=endpoint.provider,
        status="ERR",
        provider_message_id=result.provider_message_id or "",
        response_code=result.response_code,
        response_body=result.response_body,
        error_category=result.error_category or "GENERIC",
    )
    return _fail("Fallo de envío.")


def process_batch(*, max_items: int = 20) -> CommandResult:
    done = 0
    errors = 0
    for _ in range(max_items):
        res = process_one()
        if not res.ok:
            if res.detail == "No hay notificaciones pendientes.":
                break
            errors += 1
        else:
            done += 1
    return _ok({"processed": done, "errors": errors})
