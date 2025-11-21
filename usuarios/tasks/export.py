from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone


def _exports_dir() -> Path:
    base = Path(getattr(settings, "MEDIA_ROOT", settings.BASE_DIR))
    path = base / "exports" / "usuarios"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _write_csv(path: Path, headers: list[str], rows: Iterable[Iterable[str]]) -> str:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)
    return str(path)


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
    rate_limit="6/m",
    acks_late=True,
)
def export_users_csv_task(include_inactive: bool = False) -> str:
    """
    Exporta usuarios a CSV en MEDIA_ROOT/exports/usuarios/.
    Retorna ruta absoluta del archivo.
    """
    User = get_user_model()

    ts = timezone.now().strftime("%Y%m%d-%H%M%S")
    filename = f"users-{ts}{'-all' if include_inactive else ''}.csv"
    out = _exports_dir() / filename

    qs = User.objects.all().select_related().order_by("id")
    if not include_inactive:
        qs = qs.filter(is_active=True)

    headers = [
        "id",
        "username",
        "email",
        "first_name",
        "last_name",
        "is_active",
        "account_status",
        "is_teacher",
        "is_guardian",
        "is_staff_aux",
        "staff_area",
        "date_joined",
        "last_login",
    ]

    def rows():
        for u in qs.iterator(chunk_size=2000):
            yield [
                u.id,
                u.username,
                u.email or "",
                u.first_name or "",
                u.last_name or "",
                str(u.is_active),
                getattr(u, "account_status", ""),
                getattr(u, "is_teacher", False),
                getattr(u, "is_guardian", False),
                getattr(u, "is_staff_aux", False),
                getattr(u, "staff_area", "") or "",
                u.date_joined.isoformat() if u.date_joined else "",
                u.last_login.isoformat() if u.last_login else "",
            ]

    return _write_csv(out, headers, rows())
