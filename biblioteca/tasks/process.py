from __future__ import annotations

import logging
from typing import Iterable

from django.db import transaction
from django.utils import timezone

try:
    from celery import shared_task
except Exception:
    def shared_task(*d, **k):
        def deco(fn): return fn
        return deco

from ..models.domain import Book, BookCopy, Loan, Reservation, Reader
from ..services import commands as cmd

logger = logging.getLogger(__name__)


def _recompute_book_caches(book_ids: Iterable[int]) -> int:
    """
    Recalcula copies_total_cache y copies_available_cache por libro.
    """
    count = 0
    for bid in set(book_ids):
        total = BookCopy.objects.filter(book_id=bid).count()
        available = BookCopy.objects.filter(book_id=bid, status="AVAILABLE").count()
        Book.objects.filter(id=bid).update(
            copies_total_cache=total,
            copies_available_cache=available,
            updated_at=timezone.now(),
        )
        count += 1
    return count


@shared_task
@transaction.atomic
def expire_reservations() -> int:
    """
    Marca reservas vencidas (PENDING/READY con expires_at < now) como EXPIRED.
    """
    now = timezone.now()
    qs = Reservation.objects.select_for_update().filter(
        status__in=("PENDING", "READY"),
        expires_at__lt=now,
    )
    updated = qs.update(status="EXPIRED")
    logger.info("[BIBLIO][PROC] Reservations expired: %s", updated)
    return updated


@shared_task
@transaction.atomic
def auto_fulfill_reservations(limit: int = 100) -> int:
    """
    Cumple reservas READY/PENDING si hay copias AVAILABLE.
    Usa comando de negocio para generar el préstamo y actualizar estados.
    """
    done = 0
    ready = Reservation.objects.select_for_update(skip_locked=True).filter(status="READY").order_by("placed_at")[:limit]
    pend = Reservation.objects.select_for_update(skip_locked=True).filter(status="PENDING").order_by("queue_position", "placed_at")[: max(0, limit - ready.count())]
    for r in list(ready) + list(pend):
        try:
            cmd.fulfill_reservation(reservation_id=r.id) 
            done += 1
        except Exception as e:
            logger.debug("[BIBLIO][PROC] fulfill_reservation(%s) skipped: %s", r.id, e)
    logger.info("[BIBLIO][PROC] Reservations fulfilled: %s", done)
    return done


@shared_task
def recompute_caches_for_all_books(batch_size: int = 500) -> int:
    """
    Recalcula caches de disponibilidad para todos los libros (en lotes).
    """
    processed = 0
    qs = Book.objects.values_list("id", flat=True).order_by("id")
    chunk: list[int] = []
    for bid in qs:
        chunk.append(bid)
        if len(chunk) >= batch_size:
            processed += _recompute_book_caches(chunk)
            chunk = []
    if chunk:
        processed += _recompute_book_caches(chunk)
    logger.info("[BIBLIO][PROC] Book caches recomputed: %s", processed)
    return processed


@shared_task
@transaction.atomic
def autoblock_debtors(min_balance: int | float = 0) -> int:
    """
    Bloquea temporalmente lectores con deuda > min_balance.
    (Ejemplo: bloquear por 7 días)
    """
    now = timezone.now()
    until = now + timezone.timedelta(days=7)
    qs = Reader.objects.select_for_update().filter(fines_balance__gt=min_balance, status="ACTIVE")
    updated = qs.update(status="BLOCKED", blocked_until=until)
    logger.info("[BIBLIO][PROC] Readers autoblocked: %s", updated)
    return updated
