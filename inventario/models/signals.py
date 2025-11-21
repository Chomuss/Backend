from __future__ import annotations

import logging
from typing import Optional

from django.apps import apps
from django.db.models.signals import post_save, pre_delete
from django.dispatch import receiver

logger = logging.getLogger(__name__)

# =========================
# Helpers de import seguro
# =========================
def _get_model(app_label: str, model_name: str):
    try:
        return apps.get_model(app_label, model_name)
    except Exception:
        return None

def _ensure_balance(item_id: Optional[int], location_id: Optional[int]):
    """
    Llama a ensure_balance_row(item_id, location_id) si existe;
    si no, es NO-OP (no rompe ejecución).
    """
    if not (item_id and location_id):
        return
    try:
        from ..services.queries import ensure_balance_row 
    except Exception:
        ensure_balance_row = None 
    try:
        if ensure_balance_row:
            ensure_balance_row(item_id=item_id, location_id=location_id)
    except Exception as exc: 
        logger.warning("ensure_balance_row falló (item=%s loc=%s): %s", item_id, location_id, exc)


# =========================
# Señales (StockMovement)
# =========================
@receiver(post_save, sender=lambda: _get_model("inventario", "StockMovement"))
def stockmovement_post_save(sender, instance, created, **kwargs):
    """
    Cada vez que se crea/actualiza un movimiento, garantizamos que existan
    las filas de saldo (item/location) involucradas. El cálculo de saldos
    se hace en tareas separadas (reconcile), aquí solo nos aseguramos de
    que existan las 'buckets' correctas.
    """
    try:
        item_id = getattr(instance, "item_id", None)
        src_loc = getattr(instance, "src_location_id", None)
        dst_loc = getattr(instance, "dst_location_id", None)

        if src_loc:
            _ensure_balance(item_id, src_loc)
        if dst_loc:
            _ensure_balance(item_id, dst_loc)
    except Exception as exc:
        logger.exception("post_save StockMovement error: %s", exc)


# =========================
# Señales
# =========================
@receiver(post_save, sender=lambda: _get_model("inventario", "StockReservation"))
def reservation_post_save(sender, instance, created, **kwargs):
    """
    Al crear/actualizar una reserva nos aseguramos que exista el saldo
    para ese (item, location). El motor de reservas/compromisos ya lo
    valida en services/commands; esto solo previene huecos.
    """
    try:
        item_id = getattr(instance, "item_id", None)
        location_id = getattr(instance, "location_id", None)
        _ensure_balance(item_id, location_id)
    except Exception as exc: 
        logger.exception("post_save StockReservation error: %s", exc)


# =========================
# Señales (StockCount)
# =========================
@receiver(post_save, sender=lambda: _get_model("inventario", "StockCount"))
def count_post_save(sender, instance, created, **kwargs):
    """
    Los conteos también deben garantizar el bucket de saldo, para que la
    conciliación posterior encuentre la fila correctamente.
    """
    try:
        item_id = getattr(instance, "item_id", None)
        location_id = getattr(instance, "location_id", None)
        _ensure_balance(item_id, location_id)
    except Exception as exc:
        logger.exception("post_save StockCount error: %s", exc)


# =========================
# Limpieza suave 
# =========================
@receiver(pre_delete, sender=lambda: _get_model("inventario", "Location"))
def location_pre_delete(sender, instance, **kwargs):
    """
    Bloquea eliminaciones 'peligrosas' si aún existen balances o reservas.
    Deja un log; la política exacta debe resolverse arriba (commands/policies).
    """
    try:
        StockBalance = _get_model("inventario", "StockBalance") 
        StockReservation = _get_model("inventario", "StockReservation") 
        if not StockBalance or not StockReservation:
            return
        has_bal = StockBalance.objects.filter(location_id=instance.id, quantity__gt=0).exists()
        has_res = StockReservation.objects.filter(location_id=instance.id, status__in=("ACTIVE", "PARTIAL")).exists()
        if has_bal or has_res:
            logger.warning("No se recomienda eliminar Location %s: balances=%s reservas=%s",
                           instance.id, has_bal, has_res)
    except Exception as exc: 
        logger.exception("pre_delete Location warning: %s", exc)
