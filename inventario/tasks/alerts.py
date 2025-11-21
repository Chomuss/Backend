from __future__ import annotations

import logging
from django.conf import settings
from django.utils import timezone
from django.db.models import F

from ..models.domain import StockBalance

logger = logging.getLogger(__name__)

def _notify(subject: str, body: str):
    """
    Envío best-effort si existe app 'notificaciones'. Si no, log.
    """
    try:
        from notificaciones.services import commands as notif_cmd 
        channel_id = getattr(settings, "INVENTARIO_ALERTS_CHANNEL_ID", None)
        to = getattr(settings, "INVENTARIO_ALERTS_TO", None)
        if channel_id and to:
            notif_cmd.create_notification(
                channel_id=channel_id,
                to=to,
                subject=subject,
                body_text=body,
                priority="HIGH",
                metadata={"source": "inventario.alerts"},
            )
            return
    except Exception:
        pass
    logger.warning("ALERT: %s\n%s", subject, body)


def alert_low_stock(*, threshold: int = 5):
    """
    Alerta por items con available <= threshold.
    """
    qs = (
        StockBalance.objects
        .select_related("item", "location")
        .filter(on_hand__lte=F("reserved") + threshold)
        .order_by("item__sku", "location__code")
    )
    if not qs.exists():
        return 0

    lines = ["SKU,Item,Location,OnHand,Reserved,Available"]
    for b in qs:
        available = max(0, (b.on_hand or 0) - (b.reserved or 0))
        lines.append(f"{b.item.sku},{b.item.name},{b.location.code},{b.on_hand},{b.reserved},{available}")

    body = "\n".join(lines)
    _notify(subject=f"[Inventario] Alerta stock bajo (<= {threshold})", body=body)
    return qs.count()


def alert_stale_reservations(*, max_age_hours: int = 48):
    """
    Alerta por reservas activas cuya antigüedad supere X horas.
    """
    from django.utils.timezone import now
    cutoff = now() - timezone.timedelta(hours=max_age_hours)
    from ..models.domain import Reservation

    qs = Reservation.objects.filter(status="ACTIVE", created_at__lt=cutoff).select_related("item", "location")
    if not qs.exists():
        return 0

    lines = ["ID,Item,Location,Qty,CreatedAt,Hours"]
    for r in qs:
        hours = int((now() - r.created_at).total_seconds() // 3600)
        lines.append(f"{r.id},{r.item.sku},{r.location.code},{r.quantity},{r.created_at:%Y-%m-%d %H:%M},{hours}")

    body = "\n".join(lines)
    _notify(subject=f"[Inventario] Reservas antiguas (> {max_age_hours}h)", body=body)
    return qs.count()
