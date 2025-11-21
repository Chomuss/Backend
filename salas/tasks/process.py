from __future__ import annotations

import logging
from datetime import timedelta

from django.utils import timezone

from ..models.domain import Booking, SpaceClosure
from ..services import commands as cmd

logger = logging.getLogger(__name__)

from celery import shared_task

@shared_task(name="sala.process.close_finished_bookings")
def close_finished_bookings() -> dict:
    """
    Marca como COMPLETED las reservas confirmadas cuya hora de término ya pasó.
    """
    now = timezone.now()
    qs = Booking.objects.filter(
        status__in=["CONFIRMED"],
        end_at__lte=now,
        is_deleted=False,
    )
    n_ok = 0
    n_err = 0
    for b in qs:
        res = cmd.complete_booking(booking_id=b.id)
        if res.ok:
            n_ok += 1
            logger.info("[SALA][AUTO-COMPLETE] booking #%s", b.id)
        else:
            n_err += 1
            logger.warning("[SALA][AUTO-COMPLETE][FAIL] booking #%s: %s", b.id, res.detail)
    return {"completed": n_ok, "errors": n_err}


@shared_task(name="sala.process.autocancel_past_pending")
def autocancel_past_pending(grace_minutes: int = 15) -> dict:
    """
    Cancela reservas no confirmadas cuyo inicio quedó en el pasado.
    Considera estados típicos de borrador/solicitado/pendiente.
    """
    now = timezone.now()
    limit = now - timedelta(minutes=int(grace_minutes))
    qs = Booking.objects.filter(
        status__in=["DRAFT", "REQUESTED", "PENDING"],
        start_at__lte=limit,
        is_deleted=False,
    )
    n_ok = 0
    n_err = 0
    for b in qs:
        res = cmd.cancel_booking(booking_id=b.id, reason="Auto-cancel: venció ventana de confirmación")
        if res.ok:
            n_ok += 1
            logger.info("[SALA][AUTO-CANCEL] booking #%s", b.id)
        else:
            n_err += 1
            logger.warning("[SALA][AUTO-CANCEL][FAIL] booking #%s: %s", b.id, res.detail)
    return {"cancelled": n_ok, "errors": n_err}


@shared_task(name="sala.process.cancel_conflicted_with_closures")
def cancel_conflicted_with_closures() -> dict:
    """
    Cancela reservas que chocan con cierres activos o próximos (ya creados en SpaceClosure).
    Regla: si una reserva CONFIRMED/PENDING solapa con un cierre → cancelar.
    """
    now = timezone.now()
    closures = SpaceClosure.objects.filter(
        is_deleted=False,
        ends_at__gte=now,
    ).values("space_id", "starts_at", "ends_at")

    n_cancel = 0
    n_err = 0
    for cl in closures:
        qs = Booking.objects.filter(
            space_id=cl["space_id"],
            status__in=["CONFIRMED", "REQUESTED", "PENDING", "DRAFT"],
            is_deleted=False,
        ).filter(
            start_at__lt=cl["ends_at"],
            end_at__gt=cl["starts_at"],
        )
        for b in qs:
            res = cmd.cancel_booking(
                booking_id=b.id,
                reason=f"Cierre del espacio entre {cl['starts_at']} y {cl['ends_at']}",
            )
            if res.ok:
                n_cancel += 1
                logger.info("[SALA][CLOSURE-CANCEL] booking #%s", b.id)
            else:
                n_err += 1
                logger.warning("[SALA][CLOSURE-CANCEL][FAIL] booking #%s: %s", b.id, res.detail)
    return {"cancelled": n_cancel, "errors": n_err}


@shared_task(name="sala.process.purge_old_occupancy")
def purge_old_occupancy(days: int = 365) -> dict:
    """
    Purga registros de ocupación antiguos para contener el tamaño (soft delete si tu modelo lo soportara;
    nuestro OccupancyLog no tiene soft delete, así que borra definitivo).
    """
    from ..models.domain import OccupancyLog

    cutoff = timezone.now() - timedelta(days=int(days))
    qs = OccupancyLog.objects.filter(end_at__lt=cutoff)
    n = qs.count()
    qs.delete()
    logger.info("[SALA][PURGE-OCCUPANCY] %s rows < %s", n, cutoff)
    return {"deleted": n}
