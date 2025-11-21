from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

import openpyxl

from ...models.domain import (
    Observation,
    ObservationTag,
    now_dt,
)

logger = logging.getLogger(__name__)
User = get_user_model()


BOOL_TRUE = {"1", "true", "t", "yes", "y", "si", "sí"}


def _tobool(v: Any) -> bool | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s == "":
        return None
    return s in BOOL_TRUE


def _parse_json(v: Any) -> dict:
    if v is None or str(v).strip() == "":
        return {}
    try:
        return json.loads(v)
    except Exception:
        return {}


def _get_user(val: str | int | None) -> User | None:
    if not val and val != 0:
        return None
    try:
        if str(val).isdigit():
            return User.objects.filter(pk=int(val)).first()
        return User.objects.filter(username=str(val)).first()
    except Exception:
        return None


def _get_or_create_tags(slugs_csv: str | None) -> list[ObservationTag]:
    if not slugs_csv:
        return []
    slugs = [s.strip().lower() for s in str(slugs_csv).split(",") if s.strip()]
    if not slugs:
        return []
    existing = {t.slug: t for t in ObservationTag.objects.filter(slug__in=slugs)}
    missing = [s for s in slugs if s not in existing]
    for s in missing:
        existing[s] = ObservationTag.objects.create(slug=s, name=s.upper(), active=True)
    return list(existing.values())


def _iter_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            yield row


def _iter_xlsx(path: Path):
    if openpyxl is None:
        raise CommandError("openpyxl no está instalado. Instálalo o usa CSV.")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    headers = [str(c.value).strip() if c.value is not None else "" for c in next(ws.iter_rows(min_row=1, max_row=1))]
    for r in ws.iter_rows(min_row=2):
        values = []
        for c in r:
            v = c.value
            if isinstance(v, str):
                v = v.strip()
            values.append(v)
        yield dict(zip(headers, values))


class Command(BaseCommand):
    help = (
        "Importa observaciones desde CSV/XLSX. Columnas admitidas:\n"
        "student_id, period_id, course_id, type, status, severity, title, summary, occurred_at,\n"
        "sensitive, visibility_scope, consent_status, consent_record, details(JSON),\n"
        "author (id/username), coauthor (id/username), assigned_to (id/username), tag_slugs (comma), referred_to\n"
        "Si incluye 'id' y usas --update, se actualiza ese registro; si no existe, se crea."
    )

    def add_arguments(self, parser):
        parser.add_argument("--file", required=True, help="Ruta al archivo CSV/XLSX.")
        parser.add_argument("--format", choices=["csv", "xlsx"], help="Formato; si no, infiere por extensión.")
        parser.add_argument("--dry-run", action="store_true", help="No guarda cambios.")
        parser.add_argument("--update", action="store_true", help="Permite actualizar por 'id' si existe.")
        parser.add_argument("--default-author", help="Id o username del autor por defecto.")
        parser.add_argument("--limit", type=int, default=0, help="Máximo de filas a procesar (0 = todas).")

    def handle(self, *args, **opts):
        path = Path(opts["file"]).resolve()
        if not path.exists():
            raise CommandError(f"Archivo no encontrado: {path}")

        fmt = opts.get("format") or path.suffix.replace(".", "").lower()
        if fmt not in {"csv", "xlsx"}:
            raise CommandError("Formato no soportado (usa csv/xlsx).")

        iter_rows = _iter_csv if fmt == "csv" else _iter_xlsx

        default_author = _get_user(opts.get("default_author"))
        dry = bool(opts["dry_run"])
        allow_update = bool(opts["update"])
        limit = int(opts["limit"] or 0)

        created, updated, skipped, errors = 0, 0, 0, 0
        started = timezone.now()

        self.stdout.write(self.style.MIGRATE_HEADING(f"[OBS] Importando desde {path.name} ({fmt})"))
        processed = 0

        for row in iter_rows(path):
            if limit and processed >= limit:
                break
            processed += 1
            try:
                with transaction.atomic():
                    obs_id = row.get("id")
                    instance = None
                    if allow_update and obs_id and str(obs_id).isdigit():
                        instance = Observation.objects.filter(pk=int(obs_id)).first()

                    payload = {
                        "student_id": row.get("student_id"),
                        "period_id": row.get("period_id") or None,
                        "course_id": row.get("course_id") or None,
                        "type": (row.get("type") or "ACADEMICA").strip().upper(),
                        "status": (row.get("status") or "ABIERTA").strip().upper(),
                        "severity": (row.get("severity") or "BAJA").strip().upper(),
                        "title": row.get("title") or "",
                        "summary": row.get("summary") or "",
                        "occurred_at": row.get("occurred_at") or None,
                        "sensitive": _tobool(row.get("sensitive")) or False,
                        "visibility_scope": (row.get("visibility_scope") or "EQUIPO_CURSO").strip().upper(),
                        "consent_status": (row.get("consent_status") or "NO_APLICA").strip().upper(),
                        "consent_record": row.get("consent_record") or "",
                        "details": _parse_json(row.get("details")),
                        "referred_to": (row.get("referred_to") or "").strip(),
                    }

                    # usuarios
                    author = _get_user(row.get("author")) or default_author
                    coauthor = _get_user(row.get("coauthor"))
                    assigned_to = _get_user(row.get("assigned_to"))
                    tag_objs = _get_or_create_tags(row.get("tag_slugs"))

                    if not payload["student_id"]:
                        raise ValueError("student_id es obligatorio")

                    if payload["occurred_at"]:
                        # permitir yyyy-mm-dd HH:MM o yyyy-mm-dd
                        try:
                            if " " in payload["occurred_at"]:
                                payload["occurred_at"] = timezone.make_aware(
                                    timezone.datetime.strptime(payload["occurred_at"], "%Y-%m-%d %H:%M")
                                )
                            else:
                                d = timezone.datetime.strptime(payload["occurred_at"], "%Y-%m-%d")
                                payload["occurred_at"] = timezone.make_aware(
                                    timezone.datetime(d.year, d.month, d.day, 12, 0)
                                )
                        except Exception:
                            payload["occurred_at"] = now_dt()

                    if instance:
                        for f, v in payload.items():
                            if v is not None:
                                setattr(instance, f, v)
                        if author:
                            instance.author = author
                        if coauthor is not None:
                            instance.coauthor = coauthor
                        if assigned_to is not None:
                            instance.assigned_to = assigned_to
                        instance.full_clean()
                        if not dry:
                            instance.save()
                            if tag_objs:
                                instance.tags.add(*tag_objs)
                        updated += 1
                    else:
                        instance = Observation(**payload)
                        instance.author = author
                        instance.coauthor = coauthor
                        instance.assigned_to = assigned_to
                        instance.full_clean()
                        if not dry:
                            instance.save()
                            if tag_objs:
                                instance.tags.add(*tag_objs)
                        created += 1

            except Exception as e:
                errors += 1
                logger.exception("[OBS/IMPORT] Error en fila %s: %s", processed, e)
                self.stderr.write(self.style.ERROR(f"Fila {processed}: {e}"))
                continue

        elapsed = (timezone.now() - started).total_seconds()
        self.stdout.write(
            self.style.SUCCESS(
                f"[OBS] Done in {elapsed:.1f}s → created={created} updated={updated} "
                f"skipped={skipped} errors={errors}"
            )
        )
