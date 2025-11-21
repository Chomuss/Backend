from __future__ import annotations

from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from ..models.domain import Device, FeedItem


@shared_task(bind=True, ignore_result=False)
def cleanup_stale_devices(self, retire_after_days: int = 180, purge_after_days: int = 365) -> dict:
    """
    - Dispositivos sin actividad por 'retire_after_days' → status=RETIRED
    - Dispositivos muy antiguos → soft delete
    """
    now = timezone.now()
    retired_before = now - timedelta(days=int(retire_after_days))
    purge_before = now - timedelta(days=int(purge_after_days))

    retired = Device.objects.filter(
        is_deleted=False, last_seen__lt=retired_before, status__in=["ACTIVE", ""]
    ).update(status="RETIRED", updated_at=now)

    purged = Device.objects.filter(is_deleted=False, last_seen__lt=purge_before).update(
        is_deleted=True, deleted_at=now
    )

    return {"retired": retired, "purged": purged}


@shared_task(bind=True, ignore_result=False)
def normalize_feed(self, expire_past_days: int = 90) -> dict:
    """
    - Soft delete de feed vencido por más de N días.
    """
    now = timezone.now()
    cutoff = now - timedelta(days=int(expire_past_days))

    with transaction.atomic():
        expired = (
            FeedItem.objects.filter(is_deleted=False, ends_at__lt=cutoff).update(
                is_deleted=True, deleted_at=now
            )
        )

    return {"expired_softdeleted": expired}
