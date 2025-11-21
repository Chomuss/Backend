from __future__ import annotations

import csv
import io
import json
from datetime import datetime

from celery import shared_task
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from ..models.domain import Device, UserPreference


def _ts(prefix: str, ext: str) -> str:
    return f"exports/pda/{prefix}-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}.{ext}"


@shared_task(bind=True, ignore_result=False)
def export_devices_csv(self) -> dict:
    """
    Exporta dispositivos a CSV y lo guarda en el storage por defecto.
    Retorna la ruta del archivo (útil para descargar desde admin o logs).
    """
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "user_id",
            "platform",
            "device_uid",
            "name",
            "brand",
            "model",
            "os_version",
            "app_version",
            "app_build",
            "status",
            "last_ip",
            "last_seen",
            "created_at",
            "updated_at",
        ]
    )
    for d in Device.objects.filter(is_deleted=False).iterator():
        writer.writerow(
            [
                d.id,
                d.user_id,
                d.platform,
                d.device_uid,
                d.name,
                d.brand,
                d.model,
                d.os_version,
                d.app_version,
                d.app_build,
                d.status,
                d.last_ip,
                d.last_seen.isoformat() if d.last_seen else "",
                d.created_at.isoformat() if d.created_at else "",
                d.updated_at.isoformat() if d.updated_at else "",
            ]
        )

    path = _ts("devices", "csv")
    default_storage.save(path, ContentFile(buf.getvalue().encode("utf-8")))
    return {"path": path}


@shared_task(bind=True, ignore_result=False)
def export_preferences_json(self) -> dict:
    """
    Exporta preferencias a JSON (lista de objetos).
    """
    data = []
    for p in UserPreference.objects.all().iterator():
        data.append(
            {
                "id": p.id,
                "user_id": p.user_id,
                "scope": p.scope,
                "key": p.key,
                "value": p.value,
                "created_at": p.created_at.isoformat() if p.created_at else "",
                "updated_at": p.updated_at.isoformat() if p.updated_at else "",
            }
        )
    path = _ts("preferences", "json")
    default_storage.save(path, ContentFile(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")))
    return {"path": path}
