from __future__ import annotations

from datetime import timedelta
from typing import Optional

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .constraints import (
    ATTACHMENT_CONSTRAINTS,
    ATTACHMENT_INDEXES,
    ATTEMPT_CONSTRAINTS,
    ATTEMPT_INDEXES,
    ATTEMPT_STATUSES,
    CHANNELS,
    ENDPOINT_CONSTRAINTS,
    ENDPOINT_INDEXES,
    NOTIF_CONSTRAINTS,
    NOTIF_INDEXES,
    NOTIF_PRIORITIES,
    NOTIF_STATUSES,
    SUBSCRIPTION_CONSTRAINTS,
    SUBSCRIPTION_INDEXES,
    TEMPLATE_CONSTRAINTS,
    TEMPLATE_INDEXES,
    TOPIC_CONSTRAINTS,
    TOPIC_INDEXES,
)
from .managers import (
    ChannelEndpointManager,
    DeliveryAttemptManager,
    NotificationManager,
    NotificationTemplateManager,
    SubscriptionManager,
)

# ======================================================
# Bases
# ======================================================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteModel(models.Model):
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False):
        if self.is_deleted:
            return
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at"])

    def hard_delete(self, using=None):
        super().delete(using=using) 


# ======================================================
# Plantillas
# ======================================================
class NotificationTemplate(TimeStampedModel, SoftDeleteModel):
    """
    Plantilla por canal y locale. El render lo resuelven los services/adapters.
    """
    code = models.SlugField(max_length=64)
    name = models.CharField(max_length=140)
    channel = models.CharField(max_length=12, default="EMAIL") 
    locale = models.CharField(max_length=12, default="es-CL")
    subject = models.CharField(max_length=160, blank=True, default="")
    body = models.TextField()
    version = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    defaults = models.JSONField(default=dict, blank=True)

    objects = NotificationTemplateManager()

    class Meta:
        db_table = "notif_template"
        ordering = ("code", "locale", "-version")
        unique_together = (("code", "locale", "version"),)
        constraints = TEMPLATE_CONSTRAINTS
        indexes = TEMPLATE_INDEXES

    def __str__(self) -> str:
        return f"{self.code}@{self.locale} v{self.version}"

    def clean(self):
        if self.channel not in CHANNELS:
            raise ValidationError("Canal inválido.")
        if self.version < 1:
            raise ValidationError("version debe ser >= 1.")


# ======================================================
# Temas / Suscripciones (opt-in/out)
# ======================================================
class NotificationTopic(TimeStampedModel):
    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=140)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    default_channel = models.CharField(max_length=12, default="EMAIL")

    class Meta:
        db_table = "notif_topic"
        ordering = ("slug",)
        constraints = TOPIC_CONSTRAINTS
        indexes = TOPIC_INDEXES

    def __str__(self) -> str:
        return self.slug

    def clean(self):
        if self.default_channel not in CHANNELS:
            raise ValidationError("default_channel inválido.")


class Subscription(TimeStampedModel, SoftDeleteModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="notif_subscriptions"
    )
    recipient = models.CharField(max_length=160, blank=True, default="")
    channel = models.CharField(max_length=12, default="EMAIL")
    topic = models.ForeignKey(NotificationTopic, on_delete=models.CASCADE, related_name="subscriptions")

    allowed = models.BooleanField(default=True)
    reason = models.CharField(max_length=140, blank=True, default="")
    changed_at = models.DateTimeField(auto_now_add=True)

    objects = SubscriptionManager()

    class Meta:
        db_table = "notif_subscription"
        ordering = ("-changed_at", "-id")
        constraints = SUBSCRIPTION_CONSTRAINTS
        indexes = SUBSCRIPTION_INDEXES

    def __str__(self) -> str:
        who = self.recipient or (getattr(self.user, "username", None) or "user")
        return f"{who}:{self.topic.slug} → {'ON' if self.allowed else 'OFF'}"

    def clean(self):
        if self.channel not in CHANNELS:
            raise ValidationError("channel inválido.")
        if not self.user and not (self.recipient or "").strip():
            raise ValidationError("Debe indicar usuario o recipient.")


# ======================================================
# Endpoints / Proveedores
# ======================================================
class ChannelEndpoint(TimeStampedModel, SoftDeleteModel):
    """
    Configuración de proveedor por canal (SMTP/SES, Twilio, FCM, Webhook, etc.).
    Las credenciales viven en 'settings_json' (encriptadas fuera del modelo si aplica).
    """
    channel = models.CharField(max_length=12, default="EMAIL")
    provider = models.CharField(max_length=40, default="LOCAL")
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)

    rate_limit_per_minute = models.PositiveIntegerField(default=0)  
    daily_quota = models.PositiveIntegerField(default=0)      
    settings_json = models.JSONField(default=dict, blank=True)

    objects = ChannelEndpointManager()

    class Meta:
        db_table = "notif_endpoint"
        ordering = ("channel", "name")
        constraints = ENDPOINT_CONSTRAINTS
        indexes = ENDPOINT_INDEXES

    def __str__(self) -> str:
        return f"{self.channel}:{self.provider} ({self.name})"

    def clean(self):
        if self.channel not in CHANNELS:
            raise ValidationError("channel inválido para endpoint.")


# ======================================================
# Notificación (outbox)
# ======================================================
def attachment_upload_to(instance: "NotificationAttachment", filename: str) -> str:
    ts = timezone.localtime()
    return f"notificaciones/{instance.notification_id}/{ts:%Y/%m}/{filename}"


class Notification(TimeStampedModel, SoftDeleteModel):
    target_ct = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    target_id = models.PositiveIntegerField(null=True, blank=True)
    target_object = GenericForeignKey("target_ct", "target_id")

    topic = models.ForeignKey(
        NotificationTopic, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications"
    )
    template = models.ForeignKey(
        NotificationTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications"
    )

    channel = models.CharField(max_length=12, default="EMAIL")     
    priority = models.CharField(max_length=10, default="NORMAL")  
    status = models.CharField(max_length=12, default="QUEUED")    

    # Datos de envío
    sender = models.CharField(max_length=160, blank=True, default="")
    recipient = models.CharField(max_length=160)
    recipient_display = models.CharField(max_length=160, blank=True, default="")

    subject = models.CharField(max_length=160, blank=True, default="")
    body = models.TextField(blank=True, default="")  

    context = models.JSONField(default=dict, blank=True)    
    metadata = models.JSONField(default=dict, blank=True)  

    scheduled_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    retries = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True, default="")

    endpoint = models.ForeignKey(
        ChannelEndpoint, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications"
    )

    objects = NotificationManager()

    class Meta:
        db_table = "notif_outbox"
        ordering = ("-created_at", "-id")
        constraints = NOTIF_CONSTRAINTS
        indexes = NOTIF_INDEXES

    def __str__(self) -> str:
        return f"{self.channel} → {self.recipient} [{self.status}]"

    def clean(self):
        if self.channel not in CHANNELS:
            raise ValidationError("channel inválido.")
        if self.priority not in NOTIF_PRIORITIES:
            raise ValidationError("priority inválida.")
        if self.status not in NOTIF_STATUSES:
            raise ValidationError("status inválido.")

    def mark_processing(self):
        self.status = "PROCESSING"
        self.save(update_fields=["status", "updated_at"])

    def mark_sent(self, *, at: Optional[timezone.datetime] = None, metadata: dict | None = None):
        self.status = "SENT"
        self.sent_at = at or timezone.now()
        if metadata:
            self.metadata = {**(self.metadata or {}), **metadata}
        self.save(update_fields=["status", "sent_at", "metadata", "updated_at"])

    def mark_failed(self, detail: str, *, increment_retries: bool = True):
        self.status = "FAILED"
        self.last_error = (detail or "")[:4000]
        if increment_retries:
            self.retries = (self.retries or 0) + 1
        self.save(update_fields=["status", "last_error", "retries", "updated_at"])

    def cancel(self, reason: str = ""):
        self.status = "CANCELLED"
        if reason:
            self.last_error = reason[:4000]
        self.save(update_fields=["status", "last_error", "updated_at"])


class NotificationAttachment(TimeStampedModel):
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="attachments")
    title = models.CharField(max_length=140, blank=True, default="")
    file = models.FileField(upload_to=attachment_upload_to)
    mime = models.CharField(max_length=80, blank=True, default="")
    size = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "notif_attachment"
        constraints = ATTACHMENT_CONSTRAINTS
        indexes = ATTACHMENT_INDEXES
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"ATT#{self.id} notif={self.notification_id} {self.title or self.file.name}"


# ======================================================
# Intentos de entrega (modelo “real” + alias de lectura)
# ======================================================
class DeliveryAttempt(TimeStampedModel):
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="attempts")
    provider = models.CharField(max_length=40, default="LOCAL")
    status = models.CharField(max_length=8, default="OK")

    provider_message_id = models.CharField(max_length=140, blank=True, default="")
    response_code = models.CharField(max_length=40, blank=True, default="")
    response_body = models.TextField(blank=True, default="")

    tried_at = models.DateTimeField(default=timezone.now)
    duration_ms = models.PositiveIntegerField(default=0)
    error_category = models.CharField(max_length=60, blank=True, default="")

    objects = DeliveryAttemptManager()

    class Meta:
        db_table = "notif_attempt"
        ordering = ("-tried_at", "-id")
        constraints = ATTEMPT_CONSTRAINTS
        indexes = ATTEMPT_INDEXES

    def __str__(self) -> str:
        return f"TRY notif={self.notification_id} {self.status}"

    def clean(self):
        if self.status not in ATTEMPT_STATUSES:
            raise ValidationError("status de intento inválido.")


# ----------------------
# Alias NO gestionados
# ----------------------
class ChannelConfig(models.Model):
    """
    Alias NO gestionado para la misma tabla de ChannelEndpoint.
    Expone 'type' y 'settings' con los nombres que usan serializers/filters.
    """
    id = models.AutoField(primary_key=True)
    type = models.CharField(max_length=12, db_column="channel", default="EMAIL")  
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)

    rate_limit_per_minute = models.PositiveIntegerField(default=0)
    daily_quota = models.PositiveIntegerField(default=0)
    settings = models.JSONField(db_column="settings_json", default=dict, blank=True)

    class Meta:
        managed = False  
        db_table = "notif_endpoint"
        ordering = ("type", "name")

    def __str__(self) -> str:  
        return f"{self.type}:{self.name}"


class NotificationAttempt(models.Model):
    """
    Alias NO gestionado de DeliveryAttempt con propiedades de conveniencia y
    SIN relación inversa para evitar acceso duplicado (related_name='+').
    """
    id = models.AutoField(primary_key=True)

    notification = models.ForeignKey("Notification", on_delete=models.CASCADE, related_name="+")
    provider = models.CharField(max_length=40, default="LOCAL")
    status = models.CharField(max_length=8, default="OK")

    provider_message_id = models.CharField(max_length=140, blank=True, default="")
    response_code = models.CharField(max_length=40, blank=True, default="")
    response_body = models.TextField(blank=True, default="")

    tried_at = models.DateTimeField(default=timezone.now)
    duration_ms = models.PositiveIntegerField(default=0)
    error_category = models.CharField(max_length=60, blank=True, default="")

    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "notif_attempt"
        ordering = ("-created_at", "-id")

    # ---- Propiedades/alias de lectura ----
    @property
    def provider_msg_id(self) -> str:
        return self.provider_message_id

    @property
    def error_detail(self) -> str:
        if self.error_category and self.response_code:
            return f"{self.error_category}:{self.response_code}"
        return self.error_category or self.response_code or ""

    @property
    def response_payload(self) -> str:
        return self.response_body

    @property
    def finished_at(self):
        try:
            if self.tried_at and self.duration_ms:
                return self.tried_at + timedelta(milliseconds=int(self.duration_ms))
        except Exception:
            pass
        return None

    @property
    def channel(self):
        try:
            return self.notification.endpoint
        except Exception:
            return None
