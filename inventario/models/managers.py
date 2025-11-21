from __future__ import annotations

from decimal import Decimal

from django.db import models
from django.db.models import F, Sum, Value
from django.db.models.functions import Coalesce


class ItemManager(models.Manager):
    def active(self):
        return self.get_queryset().filter(status="ACTIVE")

    def search(self, q: str):
        v = (q or "").strip()
        if not v:
            return self.get_queryset()
        return self.get_queryset().filter(models.Q(sku__icontains=v) | models.Q(name__icontains=v))


class LocationManager(models.Manager):
    def active(self):
        return self.get_queryset().filter(is_active=True)


class StockBalanceQuerySet(models.QuerySet):
    def with_available(self):
        return self.annotate(available=F("on_hand") - F("reserved"))

    def for_item_location(self, item_id: int, location_id: int):
        return self.filter(item_id=item_id, location_id=location_id)

    def total_available(self, item_id: int):
        row = (
            self.filter(item_id=item_id)
            .aggregate(av=Coalesce(Sum(F("on_hand") - F("reserved")), Value(Decimal("0"))))
        )
        return row.get("av") or Decimal("0")


class StockBalanceManager(models.Manager):
    def get_queryset(self):
        return StockBalanceQuerySet(self.model, using=self._db)

    def with_available(self):
        return self.get_queryset().with_available()

    def total_available(self, item_id: int):
        return self.get_queryset().total_available(item_id)


class StockBatchQuerySet(models.QuerySet):
    def available(self):
        return self.annotate(available=F("qty_on_hand") - F("qty_reserved")).filter(available__gt=0)

    def for_item(self, item_id: int):
        return self.filter(item_id=item_id)

    def for_item_location(self, item_id: int, location_id: int):
        return self.filter(item_id=item_id, location_id=location_id)


class StockBatchManager(models.Manager):
    def get_queryset(self):
        return StockBatchQuerySet(self.model, using=self._db)

    def available(self):
        return self.get_queryset().available()


class StockMoveQuerySet(models.QuerySet):
    def incoming(self):
        return self.filter(type="IN")

    def outgoing(self):
        return self.filter(type="OUT")

    def internal(self):
        return self.filter(type="INTERNAL")

    def adjustments(self):
        return self.filter(type="ADJUSTMENT")

    def confirmed(self):
        return self.filter(status="CONFIRMED")

    def done(self):
        return self.filter(status="DONE")


class StockMoveManager(models.Manager):
    def get_queryset(self):
        return StockMoveQuerySet(self.model, using=self._db)

    def incoming(self):
        return self.get_queryset().incoming()

    def outgoing(self):
        return self.get_queryset().outgoing()

    def internal(self):
        return self.get_queryset().internal()

    def adjustments(self):
        return self.get_queryset().adjustments()

    def confirmed(self):
        return self.get_queryset().confirmed()

    def done(self):
        return self.get_queryset().done()


class ReservationQuerySet(models.QuerySet):
    def active(self):
        return self.filter(status__in=["PENDING", "ALLOCATED"])

    def expired(self):
        return self.filter(expires_at__isnull=False, expires_at__lt=models.functions.Now())


class ReservationManager(models.Manager):
    def get_queryset(self):
        return ReservationQuerySet(self.model, using=self._db)

    def active(self):
        return self.get_queryset().active()

    def expired(self):
        return self.get_queryset().expired()


class InventoryCountManager(models.Manager):
    def open(self):
        return self.get_queryset().filter(status__in=["OPEN", "IN_PROGRESS"])


class InventoryCountLineManager(models.Manager):
    pass
