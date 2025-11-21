from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List

from celery import shared_task
from django.utils import timezone

from ..models.domain import AppClient, Device


def _vtuple(v: str) -> tuple:
    """
    Convierte '1.2.3' -> (1,2,3) para comparación robusta.
    """
    if not v:
        return (0,)
    parts = []
    for p in str(v).split("."):
        try:
            parts.append(int(p))
        except Exception:
            parts.append(0)
    return tuple(parts)


@dataclass
class OutdatedDevice:
    id: int
    user_id: int | None
    platform: str
    app_version: str
    min_supported: str
    client: str
    last_seen: timezone.datetime | None


@shared_task(bind=True, ignore_result=False)
def report_outdated_clients(self) -> dict:
    """
    Detecta dispositivos con versión inferior a la mínima soportada declarada en AppClient.
    Devuelve un diccionario por (platform, package_id).
    """
    out: Dict[str, List[dict]] = defaultdict(list)

    clients = AppClient.objects.filter(is_active=True)
    by_key = {(c.platform, c.package_id): c for c in clients}

    for d in Device.objects.filter(is_deleted=False).only(
        "id", "user_id", "platform", "app_version", "last_seen"
    ):
        key = (d.platform, getattr(d, "package_id", None) or "")
        client = by_key.get(key)
        if not client or not client.min_supported_version:
            continue
        if _vtuple(d.app_version) < _vtuple(client.min_supported_version):
            out[f"{d.platform}:{client.package_id}"].append(
                {
                    "device_id": d.id,
                    "user_id": d.user_id,
                    "app_version": d.app_version,
                    "min_supported": client.min_supported_version,
                    "last_seen": d.last_seen.isoformat() if d.last_seen else None,
                }
            )

    return {"outdated": out}


@shared_task(bind=True, ignore_result=False)
def alert_blocked_devices(self) -> dict:
    """
    Reporta dispositivos en estado BLOCKED para diagnóstico.
    """
    blocked = list(
        Device.objects.filter(is_deleted=False, status="BLOCKED").values(
            "id", "user_id", "platform", "app_version", "last_ip", "last_seen"
        )
    )
    return {"blocked_count": len(blocked), "devices": blocked[:200]}
