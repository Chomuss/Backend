from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from pathlib import Path

from django.db import transaction

from celery import shared_task

logger = logging.getLogger(__name__)


@dataclass
class ReconcileResult:
    created: int = 0
    updated: int = 0
    deactivated: int = 0
    unchanged: int = 0
    errors: int = 0

@shared_task(bind=False)
def reconcile_enrollments_task(*, source_path: str, period_id: int, dry_run: bool = False) -> dict:
    """
    Toma un CSV 'fuente de verdad' y reconcilia las matrículas del período dado.
    - Crea las que falten
    - Actualiza las que cambien
    - Desactiva (o marca como 'WITHDRAWN') las que sobren
    El CSV debe traer (al menos): student_id y (course_id o group_id). period_id puede venir o se fuerza por parámetro.
    """
    try:
        from ..models.domain import Enrollment
    except Exception:
        logger.exception("No se pudo importar Enrollment")
        raise

    src = Path(source_path)
    if not src.exists():
        raise FileNotFoundError(f"No existe el archivo: {src}")

    with src.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    desired_keys: set[tuple] = set()
    has_course = "course_id" in (reader.fieldnames or [])
    has_group = "group_id" in (reader.fieldnames or [])

    if not (has_course or has_group):
        raise ValueError("El CSV de reconciliación debe incluir 'course_id' o 'group_id'.")

    def key_of(row: dict) -> tuple:
        sid = int(row.get("student_id")) if str(row.get("student_id", "")).isdigit() else row.get("student_id")
        cid = int(row.get("course_id")) if has_course and str(row.get("course_id", "")).isdigit() else row.get("course_id")
        gid = int(row.get("group_id")) if has_group and str(row.get("group_id", "")).isdigit() else row.get("group_id")
        return (sid, cid, gid)

    for r in rows:
        desired_keys.add(key_of(r))

    if hasattr(Enrollment, "period_id"):
        current = Enrollment.objects.filter(period_id=period_id)
    else:
        current = Enrollment.objects.filter(period__id=period_id)

    current_map: dict[tuple, Enrollment] = {}
    for e in current:
        sid = getattr(e, "student_id", getattr(getattr(e, "student", None), "id", None))
        cid = getattr(e, "course_id", getattr(getattr(e, "course", None), "id", None))
        gid = getattr(e, "group_id", getattr(getattr(e, "group", None), "id", None))
        current_map[(sid, cid, gid)] = e

    res = ReconcileResult()

    with transaction.atomic():
        # 1) Crear/actualizar los que están en la fuente
        for r in rows:
            try:
                k = key_of(r)
                obj = current_map.get(k)
                payload = {}

                if hasattr(Enrollment, "period_id"):
                    payload["period_id"] = period_id
                elif hasattr(Enrollment, "period"):
                    payload["period"] = period_id 

                for col in ("student_id", "course_id", "group_id"):
                    if col in r and hasattr(Enrollment, col):
                        v = r.get(col)
                        payload[col] = int(v) if str(v).isdigit() else v

                if hasattr(Enrollment, "is_active"):
                    payload["is_active"] = True
                if hasattr(Enrollment, "status"):
                    payload["status"] = "ACTIVE"

                if obj:
                    changed = False
                    for k2, v2 in payload.items():
                        if getattr(obj, k2, None) != v2:
                            setattr(obj, k2, v2)
                            changed = True
                    if changed:
                        if not dry_run:
                            obj.full_clean()
                            obj.save()
                        res.updated += 1
                    else:
                        res.unchanged += 1
                else:
                    obj = Enrollment(**payload)
                    if not dry_run:
                        obj.full_clean()
                        obj.save()
                    res.created += 1
            except Exception as e:
                logger.warning("Error reconciliando fila %s: %s", r, e)
                res.errors += 1

        # 2) Desactivar los que están en la BD pero no en la fuente
        desired_set = set(desired_keys)
        for k, obj in current_map.items():
            if k not in desired_set:
                try:
                    if hasattr(obj, "is_active"):
                        obj.is_active = False
                    if hasattr(obj, "status"):
                        obj.status = "WITHDRAWN"
                    if not dry_run:
                        obj.save(update_fields=["is_active", "status"] if hasattr(obj, "is_active") or hasattr(obj, "status") else None)
                    res.deactivated += 1
                except Exception as e:
                    logger.warning("Error desactivando %s: %s", obj.pk, e)
                    res.errors += 1

        if dry_run:
            transaction.set_rollback(True)

    logger.info("Reconciliación matrícula p%s => %s", period_id, res)
    return {
        "ok": True,
        "created": res.created,
        "updated": res.updated,
        "deactivated": res.deactivated,
        "unchanged": res.unchanged,
        "errors": res.errors,
        "dry_run": dry_run,
    }
