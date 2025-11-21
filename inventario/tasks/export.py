from __future__ import annotations

import csv
from io import StringIO
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone

from ..models.domain import StockBalance

def export_balances_csv(*, path_prefix: str = "exports/inventario") -> str:
    """
    Genera un CSV de balances (on_hand/reserved/available) y lo guarda en storage.
    Retorna la ruta (nombre) guardada en el storage por defecto.
    """
    ts = timezone.localtime()
    filename = f"{path_prefix}/balances-{ts:%Y%m%d-%H%M%S}.csv"

    headers = ["item_id", "sku", "item", "location_id", "location", "on_hand", "reserved", "available", "updated_at"]
    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(headers)

    qs = (
        StockBalance.objects
        .select_related("item", "location")
        .order_by("item__sku", "location__code")
    )
    for b in qs:
        available = max(0, (b.on_hand or 0) - (b.reserved or 0))
        w.writerow([
            b.item_id, getattr(b.item, "sku", ""), getattr(b.item, "name", ""),
            b.location_id, getattr(b.location, "code", ""),
            b.on_hand, b.reserved, available,
            getattr(b, "updated_at", None)
        ])

    content = ContentFile(buf.getvalue().encode("utf-8"))
    default_storage.save(filename, content)
    return filename
