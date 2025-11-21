from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F, Sum, Q
from django.utils import timezone

try:
    from core.models.domain import CoreLock
except Exception: 
    CoreLock = None 

from ..models.domain import (
    Item,
    Location,
    StockBalance,
    StockMovement,
    Reservation,
    InventoryCount,
    InventoryCountLine,
)

logger = logging.getLogger(__name__)


def _with_lock(name: str, owner: str):
    class _Noop:
        def __enter__(self): 
            return True
        def __exit__(self, exc_type, exc, tb): 
            return False

    if CoreLock is None:
        return _Noop()

    class _CoreLockCtx:
        def __enter__(self):
            res = CoreLock.try_acquire(name=name, owner=owner, ttl_seconds=900)
            if not res.ok:
                raise RuntimeError(f"No se pudo adquirir lock '{name}': {res.detail}")
            return True
        def __exit__(self, exc_type, exc, tb):
            CoreLock.release(name=name, owner=owner)
            return False
    return _CoreLockCtx()


@transaction.atomic
def reconcile_balances(*, since: timezone.datetime | None = None) -> dict:
    """
    Recalcula StockBalance.on_hand y .reserved para cada (item, location).
    - on_hand: suma de entradas - salidas (movimientos CONFIRMED/COMPLETED)
    - reserved: suma de reservas en estado ACTIVE
    Devuelve un pequeño resumen {updated: N, created: M}
    """
    owner = "inventario.tasks.reconcile_balances"
    with _with_lock("inventario:reconcile_balances", owner):
        mv_qs = StockMovement.objects.filter(
            status__in=("CONFIRMED", "COMPLETED")
        )
        if since:
            mv_qs = mv_qs.filter(effective_at__gte=since)

        dst = (
            mv_qs.exclude(dst_location_id__isnull=True)
            .values("item_id", "dst_location_id")
            .annotate(qty_in=Sum("quantity"))
        )
        in_map = {(r["item_id"], r["dst_location_id"]): r["qty_in"] or 0 for r in dst}

        src = (
            mv_qs.exclude(src_location_id__isnull=True)
            .values("item_id", "src_location_id")
            .annotate(qty_out=Sum("quantity"))
        )
        out_map = {(r["item_id"], r["src_location_id"]): r["qty_out"] or 0 for r in src}

        touched = set()
        touched.update(in_map.keys())
        touched.update(out_map.keys())

        updated = 0
        created = 0

        rv = (
            Reservation.objects.filter(status="ACTIVE")
            .values("item_id", "location_id")
            .annotate(qty_res=Sum("quantity"))
        )
        res_map = {(r["item_id"], r["location_id"]): r["qty_res"] or 0 for r in rv}

        for key in touched:
            item_id, loc_id = key
            q_in = in_map.get(key, 0)
            q_out = out_map.get(key, 0)
            on_hand = (q_in or 0) - (q_out or 0)
            reserved = res_map.get(key, 0)

            obj, created_flag = StockBalance.objects.select_for_update().get_or_create(
                item_id=item_id, location_id=loc_id, defaults={"on_hand": 0, "reserved": 0}
            )
            obj.on_hand = on_hand
            obj.reserved = reserved
            obj.save(update_fields=["on_hand", "reserved", "updated_at"])
            if created_flag:
                created += 1
            else:
                updated += 1

        logger.info("reconcile_balances: updated=%s created=%s rows=%s", updated, created, len(touched))
        return {"updated": updated, "created": created, "rows": len(touched)}


@transaction.atomic
def expire_reservations(*, max_age_hours: int = 48) -> int:
    """
    Expira reservas ACTIVE con created_at + max_age_hours < now.
    Retorna cantidad de filas actualizadas.
    """
    owner = "inventario.tasks.expire_reservations"
    with _with_lock("inventario:expire_reservations", owner):
        cutoff = timezone.now() - timedelta(hours=max_age_hours)
        qs = Reservation.objects.select_for_update().filter(status="ACTIVE", created_at__lt=cutoff)
        n = qs.update(status="EXPIRED", updated_at=timezone.now())
        logger.info("expire_reservations: expired=%s (cutoff=%s)", n, cutoff.isoformat())
        return n


@transaction.atomic
def autoclose_stale_counts(*, idle_days: int = 7) -> int:
    """
    Cierra conteos de inventario en estado OPEN sin líneas nuevas
    desde hace 'idle_days' días (heurística simple).
    """
    owner = "inventario.tasks.autoclose_counts"
    with _with_lock("inventario:autoclose_counts", owner):
        cutoff = timezone.now() - timedelta(days=idle_days)
        candidates = (
            InventoryCount.objects.select_for_update()
            .filter(status="OPEN")
            .annotate(last_line=max("lines__created_at"))
            .filter(Q(last_line__lt=cutoff) | Q(lines__isnull=True))
            .distinct()
        )
        total = 0
        for cnt in candidates:
            cnt.status = "CLOSED"
            cnt.closed_at = timezone.now()
            cnt.save(update_fields=["status", "closed_at", "updated_at"])
            total += 1
        logger.info("autoclose_stale_counts: closed=%s (cutoff=%s)", total, cutoff.isoformat())
        return total


def nightly_maintenance():
    """
    Tarea compuesta para ejecutar de madrugada:
    - reconcile_balances
    - expire_reservations
    - autoclose_stale_counts
    """
    stats = {}
    try:
        stats["reconcile"] = reconcile_balances()
    except Exception as exc:
        logger.exception("nightly_maintenance.reconcile failed: %s", exc)
    try:
        stats["expired"] = expire_reservations()
    except Exception as exc:
        logger.exception("nightly_maintenance.expire_reservations failed: %s", exc)
    try:
        stats["closed_counts"] = autoclose_stale_counts()
    except Exception as exc:
        logger.exception("nightly_maintenance.autoclose failed: %s", exc)
    return stats
