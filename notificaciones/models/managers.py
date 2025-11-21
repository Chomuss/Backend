from __future__ import annotations

from django.db import models
from django.utils import timezone

# =========================
# Template Manager/QS
# =========================
class NotificationTemplateQS(models.QuerySet):
    def active(self) -> "NotificationTemplateQS":
        return self.filter(is_active=True)

    def for_code(self, code: str) -> "NotificationTemplateQS":
        return self.filter(code=code)

    def for_locale(self, locale: str | None) -> "NotificationTemplateQS":
        if not locale:
            return self
        return self.filter(locale=locale)

    def latest_first(self) -> "NotificationTemplateQS":
        return self.order_by("-version", "-updated_at")


class NotificationTemplateManager(models.Manager):
    def get_queryset(self) -> NotificationTemplateQS:
        return NotificationTemplateQS(self.model, using=self._db)

    def resolve(self, *, code: str, locale: str | None = None):
        """
        Obtiene la plantilla activa más reciente para code/locale.
        """
        qs = self.get_queryset().active().for_code(code)
        if locale:
            qs = qs.for_locale(locale)
        return qs.latest_first().first()


# =========================
# Notification (outbox)
# =========================
class NotificationQS(models.QuerySet):
    def queued(self) -> "NotificationQS":
        return self.filter(status="QUEUED")

    def processing(self) -> "NotificationQS":
        return self.filter(status="PROCESSING")

    def failed(self) -> "NotificationQS":
        return self.filter(status="FAILED")

    def sent(self) -> "NotificationQS":
        return self.filter(status="SENT")

    def for_channel(self, channel: str) -> "NotificationQS":
        return self.filter(channel=channel)

    def for_recipient(self, recipient: str) -> "NotificationQS":
        return self.filter(recipient=recipient)

    def due(self, when=None) -> "NotificationQS":
        """
        Listo para enviar: QUEUED y (scheduled_at <= now o nulo)
        """
        when = when or timezone.now()
        return self.queued().filter(models.Q(scheduled_at__isnull=True) | models.Q(scheduled_at__lte=when))

    def retryable(self, *, max_retries: int = 3) -> "NotificationQS":
        return self.failed().filter(retries__lt=max_retries)

    def high_priority_first(self) -> "NotificationQS":
        # Ordena por prioridad (CRITICAL>HIGH>NORMAL>LOW) y luego por fecha creación
        priority_order = models.Case(
            models.When(priority="CRITICAL", then=models.Value(0)),
            models.When(priority="HIGH", then=models.Value(1)),
            models.When(priority="NORMAL", then=models.Value(2)),
            default=models.Value(3),
            output_field=models.IntegerField(),
        )
        return self.order_by(priority_order, "created_at")


class NotificationManager(models.Manager):
    def get_queryset(self) -> NotificationQS:
        return NotificationQS(self.model, using=self._db)

    # proxies
    def due(self, when=None) -> NotificationQS:
        return self.get_queryset().due(when=when)

    def queued(self) -> NotificationQS:
        return self.get_queryset().queued()

    def retryable(self, max_retries: int = 3) -> NotificationQS:
        return self.get_queryset().retryable(max_retries=max_retries)


# =========================
# DeliveryAttempt
# =========================
class DeliveryAttemptQS(models.QuerySet):
    def ok(self) -> "DeliveryAttemptQS":
        return self.filter(status="OK")

    def fail(self) -> "DeliveryAttemptQS":
        return self.filter(status="FAIL")


class DeliveryAttemptManager(models.Manager):
    def get_queryset(self) -> DeliveryAttemptQS: 
        return DeliveryAttemptQS(self.model, using=self._db)


# =========================
# ChannelEndpoint
# =========================
class ChannelEndpointQS(models.QuerySet):
    def active(self) -> "ChannelEndpointQS":
        return self.filter(is_active=True)

    def for_channel(self, channel: str) -> "ChannelEndpointQS":
        return self.filter(channel=channel)

    def defaults_first(self) -> "ChannelEndpointQS":
        return self.order_by(models.F("is_default").desc(nulls_last=True), "id")


class ChannelEndpointManager(models.Manager):
    def get_queryset(self) -> ChannelEndpointQS:
        return ChannelEndpointQS(self.model, using=self._db)

    def pick_for(self, *, channel: str):
        """
        Selecciona un endpoint activo para channel, priorizando el default.
        """
        return self.get_queryset().active().for_channel(channel).defaults_first().first()


# =========================
# Subscription
# =========================
class SubscriptionQS(models.QuerySet):
    def allowed(self) -> "SubscriptionQS":
        return self.filter(allowed=True)

    def forbidden(self) -> "SubscriptionQS":
        return self.filter(allowed=False)


class SubscriptionManager(models.Manager):
    def get_queryset(self) -> SubscriptionQS:
        return SubscriptionQS(self.model, using=self._db)
