from __future__ import annotations

import re
from datetime import datetime, date
from typing import Optional

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email as django_validate_email
from django.db.models import Count, Prefetch, Q
from django.utils import timezone
from django.utils.timezone import now

from ..models.domain import (
    OutboxMessage,
    MessageAttachment,
    DeliveryLog,
    InboxMessage,
    BroadcastCampaign,
    Contact,
    MessageTemplate,
)

# ======================================================
# Config / Constantes de validación
# ======================================================

DEDUP_HORIZON_MINUTES: int = getattr(settings, "MESSAGING_DEDUP_MINUTES", 30)

SUPPORTED_CHANNELS: set[str] = set(
    getattr(
        settings,
        "MESSAGING_CHANNELS",
        ("EMAIL", "SMS", "WHATSAPP", "PUSH"),
    )
)

MAX_SMS_LEN: int = getattr(settings, "MESSAGING_MAX_SMS_LEN", 1000)

ALLOWED_ATTACHMENT_CONTENT_TYPES: set[str] = set(
    getattr(
        settings,
        "MESSAGING_ALLOWED_ATTACHMENT_TYPES",
        (
            "application/pdf",
            "text/plain",
            "text/csv",
            "image/png",
            "image/jpeg",
            "image/jpg",
        ),
    )
)

MAX_ATTACHMENT_MB: int = getattr(settings, "MESSAGING_MAX_ATTACHMENT_MB", 10)
_PHONE_RE = re.compile(r"^\+?\d{7,15}$")


# ======================================================
# VALIDADORES
# ======================================================

def validate_channel(channel: str) -> None:
    if not channel or channel.upper() not in SUPPORTED_CHANNELS:
        raise ValidationError(f"Canal inválido: {channel!r}. Soportados: {sorted(SUPPORTED_CHANNELS)}")


def _validate_email(value: str) -> None:
    django_validate_email(value)


def _validate_phone(value: str) -> None:
    if not _PHONE_RE.match(value):
        raise ValidationError("Teléfono inválido. Use solo dígitos y un '+' opcional (7–15 dígitos).")


def validate_recipient_for_channel(
    *,
    channel: str,
    to_email: str = "",
    to_phone: str = "",
    contact_email: str = "",
    contact_phone: str = "",
) -> None:
    """
    Verifica que haya destino válido según el canal y valida formato.
    - EMAIL  -> requiere email (to_email o contact_email)
    - SMS/WHATSAPP -> requiere phone (to_phone o contact_phone)
    - PUSH -> no se valida destino aquí (depende del proveedor)
    """
    ch = (channel or "").upper()
    if ch == "EMAIL":
        email = (to_email or contact_email or "").strip()
        if not email:
            raise ValidationError("Para canal EMAIL debe indicar 'to_email' o tener email en el contacto.")
        _validate_email(email)
    elif ch in {"SMS", "WHATSAPP"}:
        phone = (to_phone or contact_phone or "").strip()
        if not phone:
            raise ValidationError(f"Para canal {ch} debe indicar 'to_phone' o tener teléfono en el contacto.")
        _validate_phone(phone)
    elif ch == "PUSH":
        pass
    else:
        if ch not in SUPPORTED_CHANNELS:
            raise ValidationError(f"Canal no soportado: {channel}")


def validate_content_for_channel(
    *,
    channel: str,
    subject: str = "",
    body: str = "",
    has_template: bool = False,
) -> None:
    """
    Reglas mínimas por canal:
      - Si no hay template, 'body' no puede venir vacío.
      - EMAIL: subject obligatorio si no viene de template.
      - SMS/WHATSAPP: límite de longitud.
    """
    ch = (channel or "").upper()

    if not has_template and not (body or "").strip():
        raise ValidationError("El cuerpo del mensaje ('body') es obligatorio si no se usa template.")

    if ch == "EMAIL":
        if not has_template and not (subject or "").strip():
            raise ValidationError("Para EMAIL, 'subject' es obligatorio si no se usa template.")
        if subject and len(subject) > 240:
            raise ValidationError("El 'subject' es demasiado largo (máx. 240 caracteres).")

    if ch in {"SMS", "WHATSAPP"} and body:
        if len(body) > MAX_SMS_LEN:
            raise ValidationError(f"El cuerpo excede el máximo permitido para {ch} ({MAX_SMS_LEN} caracteres).")


def _ensure_aware(dt: datetime) -> datetime:
    """Convierte un datetime naive a aware con la zona actual."""
    if timezone.is_naive(dt):
        return timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def validate_schedule_datetime(*, scheduled_at) -> None:
    """
    Acepta None | date | datetime (naive o aware).
    Si viene pasado en el tiempo -> error.
    """
    if scheduled_at is None:
        return

    if isinstance(scheduled_at, date) and not isinstance(scheduled_at, datetime):
        scheduled_dt = datetime.combine(scheduled_at, datetime.min.time())
        scheduled_dt = _ensure_aware(scheduled_dt)
    elif isinstance(scheduled_at, datetime):
        scheduled_dt = _ensure_aware(scheduled_at)
    else:
        raise ValidationError("scheduled_at debe ser date o datetime.")

    if scheduled_dt < now():
        raise ValidationError("La fecha/hora de programación (scheduled_at) no puede estar en el pasado.")


def validate_attachment(file_obj) -> None:
    """
    Valida un archivo subido (MessageAttachment):
      - Debe tener tamaño > 0 y <= MAX_ATTACHMENT_MB
      - Tipo de contenido permitido (si está disponible)
    """
    if not file_obj:
        raise ValidationError("No se recibió archivo de adjunto.")

    # Tamaño
    size = int(getattr(file_obj, "size", 0) or 0)
    if size <= 0:
        raise ValidationError("El adjunto está vacío.")
    max_bytes = MAX_ATTACHMENT_MB * 1024 * 1024
    if size > max_bytes:
        raise ValidationError(f"El adjunto excede el tamaño máximo de {MAX_ATTACHMENT_MB} MB.")

    ct = (getattr(file_obj, "content_type", "") or "").lower()
    if ct and ALLOWED_ATTACHMENT_CONTENT_TYPES and ct not in ALLOWED_ATTACHMENT_CONTENT_TYPES:
        raise ValidationError(
            f"Tipo de archivo no permitido ({ct}). Permitidos: {sorted(ALLOWED_ATTACHMENT_CONTENT_TYPES)}"
        )


# ======================================================
# QUERIES / LISTADOS 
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


def get_inbox_detail(pk: int) -> Optional[InboxMessage]:
    return InboxMessage.objects.select_related("in_reply_to").filter(id=pk).first()


def list_inbox(*, channel: Optional[str] = None, since: Optional[datetime] = None, search: Optional[str] = None):
    qs = InboxMessage.objects.select_related("in_reply_to")
    if channel:
        qs = qs.filter(channel=channel)
    if since:
        qs = qs.filter(received_at__gte=since)
    if search:
        qs = qs.filter(Q(subject__icontains=search) | Q(body__icontains=search) | Q(sender__icontains=search))
    return qs.order_by("-received_at", "-id")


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

# --- límites para colecciones de adjuntos ---
MAX_ATTACHMENTS: int = getattr(settings, "MESSAGING_MAX_ATTACHMENTS", 5)
MAX_TOTAL_MB: int = getattr(settings, "MESSAGING_MAX_TOTAL_MB", 20)


def validate_attachments(files, *, max_items: int | None = None, total_max_mb: int | None = None) -> None:
    """
    Valida una colección de adjuntos.
    - Verifica cantidad máxima (MAX_ATTACHMENTS o parámetro).
    - Verifica peso total máximo (MAX_TOTAL_MB o parámetro).
    - Aplica validate_attachment() a cada archivo.

    Acepta iterables de UploadedFile (DRF/Django) o similares con .size y .content_type.
    Lanza ValidationError si algo no cumple.
    """
    if not files:
        return

    try:
        files = list(files)
    except TypeError:
        files = [files]

    max_items = max_items if max_items is not None else MAX_ATTACHMENTS
    total_max_mb = total_max_mb if total_max_mb is not None else MAX_TOTAL_MB

    if max_items and len(files) > max_items:
        raise ValidationError(f"Máximo {max_items} adjunto(s) permitido(s).")

    total_bytes = 0
    for f in files:
        validate_attachment(f)
        total_bytes += int(getattr(f, "size", 0) or 0)

    # Peso total
    total_max_bytes = int(total_max_mb) * 1024 * 1024 if total_max_mb else None
    if total_max_bytes and total_bytes > total_max_bytes:
        # formatea MB con una cifra
        total_mb = total_bytes / (1024 * 1024)
        raise ValidationError(
            f"El tamaño total de adjuntos ({total_mb:.1f} MB) supera el máximo permitido de {total_max_mb} MB."
        )
