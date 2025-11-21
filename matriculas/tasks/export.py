from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Optional

from django.conf import settings
from django.utils.timezone import now

logger = logging.getLogger(__name__)

from celery import shared_task


@shared_task(bind=False)
def export_enrollments_task(*, period_id: Optional[int] = None, status: Optional[str] = None) -> str:
    """
    Exporta matrículas a CSV y retorna la ruta del archivo generado.
    Filtros opcionales: period_id, status.
    """
    try:
        from ..models.domain import Enrollment
    except Exception as e:
        logger.exception("No se pudo importar Enrollment")
        raise

    qs = Enrollment.objects.all().order_by("id")
    if period_id is not None:
        if hasattr(Enrollment, "period_id"):
            qs = qs.filter(period_id=period_id)
        elif hasattr(Enrollment, "period"):
            qs = qs.filter(period__id=period_id)
    if status:
        if hasattr(Enrollment, "status"):
            qs = qs.filter(status=status)
        elif hasattr(Enrollment, "is_active"):
            qs = qs.filter(is_active=(status.upper() in ("ACTIVE", "ACTIVA", "TRUE", "1")))

    media_root = Path(getattr(settings, "MEDIA_ROOT", "."))
    out_dir = media_root / "exports" / "enrollments"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = now().strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"enrollments_{period_id or 'all'}_{ts}.csv"

    fieldnames = [
        "id",
        "student_id",
        "course_id",
        "group_id",
        "period_id",
        "status",
        "created_at",
    ]

    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for e in qs.iterator():
            writer.writerow({
                "id": getattr(e, "id", ""),
                "student_id": getattr(e, "student_id", getattr(getattr(e, "student", None), "id", "")),
                "course_id": getattr(e, "course_id", getattr(getattr(e, "course", None), "id", "")),
                "group_id": getattr(e, "group_id", getattr(getattr(e, "group", None), "id", "")),
                "period_id": getattr(e, "period_id", getattr(getattr(e, "period", None), "id", "")),
                "status": getattr(e, "status", "ACTIVE" if getattr(e, "is_active", True) else "INACTIVE"),
                "created_at": getattr(e, "created_at", ""),
            })

    logger.info("Exportadas %s matrículas a %s", qs.count(), out_path)
    return str(out_path)
