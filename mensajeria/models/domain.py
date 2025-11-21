from __future__ import annotations

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from .managers import (
    OutboxManager,
    CampaignManager,
    InboxManager,
)
from .constraints import (
    CONTACT_INDEXES,
    TEMPLATE_CONSTRAINTS,
    TEMPLATE_INDEXES,
    OUTBOX_CONSTRAINTS,
    OUTBOX_INDEXES,
    INBOX_CONSTRAINTS,
    INBOX_INDEXES,
    ATTACHMENT_CONSTRAINTS,
    ATTACHMENT_INDEXES,
    LOG_CONSTRAINTS,
    LOG_INDEXES,
    CAMPAIGN_CONSTRAINTS,
    CAMPAIGN_INDEXES,
)

User = get_user_model()


# =====================================================
# Constantes
# =====================================================
CHANNELS = ("EMAIL", "SMS", "WHATSAPP", "PUSH", "INAPP")
OUTBOX_STATUSES = ("PENDING", "SCHEDULED", "SENDING", "SENT", "FAILED", "CANCELLED", "BOUNCED")
PRIORITIES = ("LOW", "NORMAL", "HIGH", "URGENT")

INBOX_DIRECTIONS = ("IN", "OUT") 

CAMPAIGN_STATUSES = ("DRAFT", "SCHEDULED", "RUNNING", "PAUSED", "COMPLETED", "CANCELLED")


def now_dt():
    return timezone.now()


def upload_path(instance: "MessageAttachment", filename: str) -> str:
    ts = timezone.localtime()
    return f"mensajeria/outbox/{instance.message_id}/{ts:%Y/%m}/{filename}"


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


# =====================================================
# Contacto básico
# =====================================================
class Contact(TimeStampedModel):
    """
    Receptor genérico. Si se desea vincular con usuarios/guardianes/etc.,
    puede poblarse external_* y/o user.
    """
    name = models.CharField("Nombre", max_length=140)
    email = models.EmailField("Email", blank=True, default="")
    phone = models.CharField("Teléfono", max_length=24, blank=True, default="")
    locale = models.CharField("Locale", max_length=16, blank=True, default="")  # p.ej. es-CL

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    external_id = models.CharField("ID externo", max_length=64, blank=True, default="")
    external_source = models.CharField("Fuente externa", max_length=32, blank=True, default="")

    class Meta:
        db_table = "msg_contact"
        ordering = ("name",)
        indexes = CONTACT_INDEXES

    def __str__(self) -> str:
        return f"{self.name} <{self.email or self.phone or '—'}>"


# =====================================================
# Plantillas
# =====================================================
class MessageTemplate(TimeStampedModel):
    code = models.SlugField("Código", max_length=64, unique=True)
    name = models.CharField("Nombre", max_length=120)
    channel = models.CharField("Canal", max_length=16, default="EMAIL")
    locale = models.CharField("Locale", max_length=16, blank=True, default="")  # ej. es-CL
    subject = models.CharField("Asunto (email)", max_length=140, blank=True, default="")
    body = models.TextField("Cuerpo (texto/HTML)")
    active = models.BooleanField("Activa", default=True)
    version = models.PositiveIntegerField("Versión", default=1)
    meta = models.JSONField("Metadatos", blank=True, default=dict)

    class Meta:
        db_table = "msg_template"
        ordering = ("code", "-version")
        constraints = TEMPLATE_CONSTRAINTS
        indexes = TEMPLATE_INDEXES

    def __str__(self) -> str:
        return f"TEMPLATE {self.code}@v{self.version} [{self.channel}]"

    def clean(self):
        if self.channel not in CHANNELS:
            raise ValidationError("Canal inválido.")
        if self.channel == "EMAIL" and not self.subject.strip():
            raise ValidationError("Para EMAIL, 'subject' es obligatorio.")
        if not self.body.strip():
            raise ValidationError("El cuerpo de la plantilla no puede estar vacío.")


# =====================================================
# Campañas (envíos masivos)
# =====================================================
class BroadcastCampaign(TimeStampedModel):
    name = models.CharField("Nombre", max_length=140)
    channel = models.CharField("Canal", max_length=16, default="EMAIL")
    status = models.CharField("Estado", max_length=16, default="DRAFT")
    template = models.ForeignKey(MessageTemplate, on_delete=models.PROTECT, related_name="campaigns", null=True, blank=True)
    filters = models.JSONField("Filtros/Audiencia", blank=True, default=dict)
    scheduled_at = models.DateTimeField("Programada en", null=True, blank=True)
    started_at = models.DateTimeField("Inició en", null=True, blank=True)
    finished_at = models.DateTimeField("Terminó en", null=True, blank=True)

    total_targets = models.PositiveIntegerField("Destinatarios", default=0)
    sent_count = models.PositiveIntegerField("Enviados OK", default=0)
    fail_count = models.PositiveIntegerField("Fallidos", default=0)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="msg_campaigns")

    objects: CampaignManager = CampaignManager()

    class Meta:
        db_table = "msg_campaign"
        ordering = ("-created_at",)
        constraints = CAMPAIGN_CONSTRAINTS
        indexes = CAMPAIGN_INDEXES

    def __str__(self) -> str:
        return f"CAMPAIGN#{self.id} {self.name} [{self.status}]"

    def clean(self):
        if self.channel not in CHANNELS:
            raise ValidationError("Canal inválido.")
        if self.status not in CAMPAIGN_STATUSES:
            raise ValidationError("Estado de campaña inválido.")
        if self.scheduled_at and self.scheduled_at < self.created_at:
            raise ValidationError("scheduled_at no puede ser anterior a created_at.")

    @transaction.atomic
    def mark_running(self):
        self.status = "RUNNING"
        self.started_at = now_dt()
        self.save(update_fields=["status", "started_at", "updated_at"])

    @transaction.atomic
    def mark_completed(self):
        self.status = "COMPLETED"
        self.finished_at = now_dt()
        self.save(update_fields=["status", "finished_at", "updated_at"])


# =====================================================
# Bandeja de salida
# =====================================================
class OutboxMessage(TimeStampedModel):
    # Enrutamiento
    channel = models.CharField("Canal", max_length=16, default="EMAIL")
    status = models.CharField("Estado", max_length=16, default="PENDING")
    priority = models.CharField("Prioridad", max_length=8, default="NORMAL")

    # Destinatario
    to_contact = models.ForeignKey(Contact, on_delete=models.SET_NULL, null=True, blank=True, related_name="outbox")
    to_email = models.EmailField("Para (email)", blank=True, default="")
    to_phone = models.CharField("Para (tel)", max_length=24, blank=True, default="")

    # Contenido
    subject = models.CharField("Asunto", max_length=140, blank=True, default="")
    body = models.TextField("Cuerpo (texto/HTML)")
    template = models.ForeignKey(MessageTemplate, on_delete=models.SET_NULL, null=True, blank=True)
    template_context = models.JSONField("Contexto", blank=True, default=dict)

    # Programación / estado envío
    scheduled_at = models.DateTimeField("Programado en", null=True, blank=True)
    sent_at = models.DateTimeField("Enviado en", null=True, blank=True)
    provider_message_id = models.CharField("ID proveedor", max_length=120, blank=True, default="")
    retries = models.PositiveSmallIntegerField("Reintentos", default=0)
    max_retries = models.PositiveSmallIntegerField("Máx reintentos", default=3)
    last_error = models.TextField("Último error", blank=True, default="")
    dedup_key = models.CharField("Clave de deduplicación", max_length=64, blank=True, default="")

    # Trazabilidad con objetos del dominio
    related_ct = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    related_id = models.PositiveIntegerField(null=True, blank=True)
    related_object = GenericForeignKey("related_ct", "related_id")

    # Campaña
    campaign = models.ForeignKey(BroadcastCampaign, on_delete=models.SET_NULL, null=True, blank=True, related_name="messages")

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="outbox_created")

    objects: OutboxManager = OutboxManager()

    class Meta:
        db_table = "msg_outbox"
        ordering = ("-created_at", "-id")
        constraints = OUTBOX_CONSTRAINTS
        indexes = OUTBOX_INDEXES

    def __str__(self) -> str:
        target = self.to_email or self.to_phone or (self.to_contact and self.to_contact.name) or "?"
        return f"OUTBOX#{self.id} {self.channel}→{target} [{self.status}]"

    # -----------------------
    # Reglas / validaciones
    # -----------------------
    def clean(self):
        if self.channel not in CHANNELS:
            raise ValidationError("Canal inválido.")
        if self.status not in OUTBOX_STATUSES:
            raise ValidationError("Estado de outbox inválido.")
        if self.priority not in PRIORITIES:
            raise ValidationError("Prioridad inválida.")

        # Requerimientos mínimos por canal
        if self.channel == "EMAIL":
            if not (self.to_email or (self.to_contact and self.to_contact.email)):
                raise ValidationError("EMAIL requiere destinatario email.")
            if not self.subject.strip():
                raise ValidationError("EMAIL requiere 'subject'.")
        if self.channel in {"SMS", "WHATSAPP"}:
            if not (self.to_phone or (self.to_contact and self.to_contact.phone)):
                raise ValidationError(f"{self.channel} requiere teléfono destino.")

        if self.scheduled_at and self.scheduled_at < self.created_at:
            raise ValidationError("scheduled_at no puede ser anterior a created_at.")
        if self.retries > self.max_retries:
            raise ValidationError("retries no puede superar max_retries.")

        if not self.body.strip() and not self.template_id:
            raise ValidationError("Debe especificar 'body' o una 'template'.")

    # -----------------------
    # Acciones comunes
    # -----------------------
    def can_send_now(self) -> bool:
        if self.status not in {"PENDING", "SCHEDULED", "FAILED"}:
            return False
        if self.status == "FAILED" and self.retries >= self.max_retries:
            return False
        if self.scheduled_at and self.scheduled_at > now_dt():
            return False
        return True

    @transaction.atomic
    def mark_sending(self):
        self.status = "SENDING"
        self.save(update_fields=["status", "updated_at"])

    @transaction.atomic
    def mark_sent(self, provider_id: str | None = None):
        self.status = "SENT"
        self.sent_at = now_dt()
        if provider_id:
            self.provider_message_id = provider_id
        self.save(update_fields=["status", "sent_at", "provider_message_id", "updated_at"])

    @transaction.atomic
    def mark_failed(self, error: str):
        self.status = "FAILED"
        self.retries = (self.retries or 0) + 1
        self.last_error = (error or "")[:2000]
        self.save(update_fields=["status", "retries", "last_error", "updated_at"])


# =====================================================
# Adjuntos de mensajes (email principalmente)
# =====================================================
class MessageAttachment(TimeStampedModel):
    message = models.ForeignKey(OutboxMessage, on_delete=models.CASCADE, related_name="attachments")
    title = models.CharField("Título", max_length=140, blank=True, default="")
    file = models.FileField("Archivo", upload_to=upload_path)
    content_type = models.CharField("MIME", max_length=80, blank=True, default="")
    size = models.PositiveIntegerField("Tamaño (bytes)", default=0)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="msg_uploads")

    class Meta:
        db_table = "msg_attachment"
        ordering = ("-created_at",)
        constraints = ATTACHMENT_CONSTRAINTS
        indexes = ATTACHMENT_INDEXES

    def __str__(self) -> str:
        return f"ATT#{self.id} msg={self.message_id} {self.title or self.file.name}"


# =====================================================
# Log de entregas
# =====================================================
class DeliveryLog(TimeStampedModel):
    message = models.ForeignKey(OutboxMessage, on_delete=models.CASCADE, related_name="logs")
    attempt_no = models.PositiveSmallIntegerField("Intento", default=1)
    provider = models.CharField("Proveedor", max_length=48, blank=True, default="")
    status = models.CharField("Estado", max_length=16, default="PENDING")
    duration_ms = models.PositiveIntegerField("Duración (ms)", default=0)

    request_payload = models.JSONField("Payload", blank=True, default=dict)
    response_payload = models.JSONField("Respuesta", blank=True, default=dict)
    error_code = models.CharField("Error code", max_length=64, blank=True, default="")
    error_message = models.TextField("Error message", blank=True, default="")

    class Meta:
        db_table = "msg_delivery_log"
        ordering = ("-created_at",)
        constraints = LOG_CONSTRAINTS
        indexes = LOG_INDEXES

    def __str__(self) -> str:
        return f"LOG#{self.id} msg={self.message_id} [{self.status}]"


# =====================================================
# Bandeja de entrada (webhooks / respuestas)
# =====================================================
class InboxMessage(TimeStampedModel):
    direction = models.CharField("Dirección", max_length=4, default="IN")  # IN/OUT
    channel = models.CharField("Canal", max_length=16, default="EMAIL")
    external_id = models.CharField("ID externo", max_length=128, blank=True, default="")

    sender = models.CharField("Remitente", max_length=140, blank=True, default="")
    recipient = models.CharField("Destinatario", max_length=140, blank=True, default="")
    subject = models.CharField("Asunto", max_length=140, blank=True, default="")
    body = models.TextField("Cuerpo", blank=True, default="")
    received_at = models.DateTimeField("Recibido en", default=now_dt)

    in_reply_to = models.ForeignKey(OutboxMessage, on_delete=models.SET_NULL, null=True, blank=True, related_name="inbox_replies")
    
    related_ct = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    related_id = models.PositiveIntegerField(null=True, blank=True)
    related_object = GenericForeignKey("related_ct", "related_id")

    objects: InboxManager = InboxManager()

    class Meta:
        db_table = "msg_inbox"
        ordering = ("-received_at", "-id")
        constraints = INBOX_CONSTRAINTS
        indexes = INBOX_INDEXES

    def __str__(self) -> str:
        return f"INBOX#{self.id} {self.channel} {self.sender}→{self.recipient}"
