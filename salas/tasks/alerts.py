from __future__ import annotations

import logging
from datetime import timedelta

from django.utils import timezone
from ..models.domain import Booking

logger = logging.getLogger(__name__)

from celery import shared_task


@shared_task(name="sala.alerts.upcoming_bookings")
def alert_upcoming_bookings(window_minutes: int = 30) -> dict:
    """
    Devuelve (y registra) las reservas que comienzan en la ventana indicada.
    Útil para enviar notificaciones (integración opcional con tu app de notificaciones).
    """
    now = timezone.now()
    soon = now + timedelta(minutes=int(window_minutes))

    qs = Booking.objects.filter(
        status__in=["CONFIRMED"],
        start_at__gte=now,
        start_at__lte=soon,
        is_deleted=False,
    ).select_related("space", "created_by")

    data = []
    for b in qs:
        item = {
            "id": b.id,
            "space": getattr(b.space, "code", None),
            "title": b.title,
            "start_at": b.start_at.isoformat(),
            "end_at": b.end_at.isoformat(),
            "created_by": getattr(getattr(b, "created_by", None), "username", None),
        }
        data.append(item)
        logger.info("[SALA][UPCOMING] #%s %s %s → %s", b.id, item["space"], b.start_at, b.end_at)


    return {"count": len(data), "results": data}


@shared_task(name="sala.alerts.capacity_warnings")
def alert_capacity_warnings() -> dict:
    """
    Detecta reservas confirmadas que exceden la capacidad declarada del espacio.
    Solo loguea; tu orquestación puede enganchar notificaciones si lo deseas.
    """
    now = timezone.now()
    qs = (
        Booking.objects.select_related("space")
        .filter(
            status__in=["CONFIRMED"],
            end_at__gte=now,
            is_deleted=False,
        )
    )
    warnings = []
    for b in qs:
        cap = getattr(b.space, "capacity", 0) or 0
        if cap and (b.occupant_count or 0) > cap:
            msg = f"Reserva #{b.id} en {b.space.code}: {b.occupant_count} > capacidad {cap}"
            logger.warning("[SALA][CAPACITY] %s", msg)
            warnings.append({"booking_id": b.id, "space": b.space.code, "occupants": b.occupant_count, "capacity": cap})
    return {"count": len(warnings), "results": warnings}
