from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from django.db import transaction

logger = logging.getLogger(__name__)

from celery import shared_task


@dataclass
class ImportResult:
    created: int = 0
    updated: int = 0
    skipped: int = 0
    errors: int = 0
    detail: str = ""


def _parse_bool(val: str | bool | int | None) -> Optional[bool]:
    if val is None:
        return None
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    if s in ("1", "true", "t", "yes", "y", "si", "sí"):
        return True
    if s in ("0", "false", "f", "no", "n"):
        return False
    return None


@shared_task(bind=False)
def import_enrollments_task(*, file_path: str, dry_run: bool = False) -> dict:
    """
    Importa matrículas desde un CSV. Retorna conteos (created/updated/skipped/errors).
    Columnas esperadas (flexible): student_id, course_id o group_id, period_id, status|is_active
    Si existe una matrícula equivalente, se actualiza; si no, se crea.
    """
    try:
        from ..models.domain import Enrollment
    except Exception:
        logger.exception("No se pudo importar Enrollment")
        raise

    p = Path(file_path)
    if not p.exists():
        raise FileNotFoundError(f"No existe el archivo: {p}")

    res = ImportResult()

    with p.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    match_keys = []
    for key in ("student_id", "course_id", "group_id", "period_id"):
        if key in (reader.fieldnames or []):
            match_keys.append(key)

    def _get_match_filter(row: dict):
        filt = {}
        for k in match_keys:
            v = row.get(k)
            if v in ("", None):
                continue
            filt[k] = int(v) if str(v).isdigit() else v
        return filt

    with transaction.atomic():
        for i, row in enumerate(rows, start=1):
            try:
                filt = _get_match_filter(row)
                if not filt:
                    res.skipped += 1
                    continue

                obj = Enrollment.objects.filter(**filt).first()
                is_active = None
                status = (row.get("status") or "").strip().upper()
                if "is_active" in row:
                    is_active = _parse_bool(row.get("is_active"))
                elif status:
                    is_active = True if status in ("ACTIVE", "ACTIVA") else False

                payload = {}
                for col in ("student_id", "course_id", "group_id", "period_id"):
                    if col in row and hasattr(Enrollment, col):
                        v = row.get(col)
                        payload[col] = int(v) if str(v).isdigit() else v
                if hasattr(Enrollment, "status") and status:
                    payload["status"] = status
                if hasattr(Enrollment, "is_active") and is_active is not None:
                    payload["is_active"] = is_active

                if obj:
                    # update
                    for k, v in payload.items():
                        setattr(obj, k, v)
                    if not dry_run:
                        obj.full_clean()
                        obj.save()
                    res.updated += 1
                else:
                    # create
                    obj = Enrollment(**payload)
                    if not dry_run:
                        obj.full_clean()
                        obj.save()
                    res.created += 1
            except Exception as e:
                logger.warning("Error en fila %s: %s", i, e)
                res.errors += 1

        if dry_run:
            transaction.set_rollback(True)

    logger.info("Import enrollments: %s", res)
    return {
        "ok": True,
        "created": res.created,
        "updated": res.updated,
        "skipped": res.skipped,
        "errors": res.errors,
        "dry_run": dry_run,
    }
