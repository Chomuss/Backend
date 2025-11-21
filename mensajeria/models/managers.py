from __future__ import annotations

from django.db import models
from django.utils import timezone


# =====================================================
# Outbox QS / Manager
# =====================================================
class OutboxQS(models.QuerySet):
    def pending(self) -> "OutboxQS":
        return self.filter(status__in=("PENDING", "SCHEDULED"))

    def failed(self) -> "OutboxQS":
        return self.filter(status="FAILED")

    def retryable(self) -> "OutboxQS":
        return self.filter(status="FAILED").filter(models.F("retries") < models.F("max_retries"))

    def due(self) -> "OutboxQS":
        now = timezone.now()
        return self.filter(
            models.Q(scheduled_at__isnull=True) | models.Q(scheduled_at__lte=now),
            status__in=("PENDING", "SCHEDULED"),
        )

    def for_channel(self, channel: str) -> "OutboxQS":
        return self.filter(channel=channel)

    def prioritized(self) -> "OutboxQS":
        """
        Orden razonable para workers: prioridad > fecha programada/creación.
        """
        priority_order = models.Case(
            models.When(priority="URGENT", then=models.Value(0)),
            models.When(priority="HIGH", then=models.Value(1)),
            models.When(priority="NORMAL", then=models.Value(2)),
            default=models.Value(3),
            output_field=models.IntegerField(),
        )
        return self.order_by(priority_order, models.F("scheduled_at").asc(nulls_first=True), "created_at")


class OutboxManager(models.Manager):
    def get_queryset(self) -> OutboxQS: 
        return OutboxQS(self.model, using=self._db)

    def pending(self) -> OutboxQS:
        return self.get_queryset().pending()

    def retryable(self) -> OutboxQS:
        return self.get_queryset().retryable()

    def due(self) -> OutboxQS:
        return self.get_queryset().due()

    def pickup_batch(self, *, channel: str | None = None, limit: int = 50) -> OutboxQS:
        qs = self.get_queryset().due()
        if channel:
            qs = qs.for_channel(channel)
        return qs.prioritized()[:limit]


# =====================================================
# Campaign QS / Manager
# =====================================================
class CampaignQS(models.QuerySet):
    def active(self) -> "CampaignQS":
        return self.exclude(status__in=("COMPLETED", "CANCELLED"))

    def scheduled(self) -> "CampaignQS":
        return self.filter(status="SCHEDULED")

    def running(self) -> "CampaignQS":
        return self.filter(status="RUNNING")


class CampaignManager(models.Manager):
    def get_queryset(self) -> CampaignQS:
        return CampaignQS(self.model, using=self._db)

    def active(self) -> CampaignQS:
        return self.get_queryset().active()

    def scheduled(self) -> CampaignQS:
        return self.get_queryset().scheduled()

    def running(self) -> CampaignQS:
        return self.get_queryset().running()


# =====================================================
# Inbox QS / Manager
# =====================================================
class InboxQS(models.QuerySet):
    def inbound(self) -> "InboxQS":
        return self.filter(direction="IN")

    def since(self, dt) -> "InboxQS":
        return self.filter(received_at__gte=dt)


class InboxManager(models.Manager):
    def get_queryset(self) -> InboxQS: 
        return InboxQS(self.model, using=self._db)

    def inbound(self) -> InboxQS:
        return self.get_queryset().inbound()
