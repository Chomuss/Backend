from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ...models.domain import TimetableEntry, BlockDefinition, Room

logger = logging.getLogger(__name__)


DAY_ALIASES = {
    "1": 1, "lunes": 1, "lun": 1, "mon": 1,
    "2": 2, "martes": 2, "mar": 2, "tue": 2,
    "3": 3, "miercoles": 3, "mie": 3, "wed": 3,
    "4": 4, "jueves": 4, "jue": 4, "thu": 4,
    "5": 5, "viernes": 5, "vie": 5, "fri": 5,
    "6": 6, "sabado": 6, "sab": 6, "sat": 6,
    "7": 7, "domingo": 7, "dom": 7, "sun": 7,
}


@dataclass
class RowIn:
    period_id: int
    day_of_week: int
    block_code: str | None
    block_id: int | None
    course_subject_id: int
    teacher_id: Optional[int]
    room_code: Optional[str]
    room_id: Optional[int]
    notes: str


def _parse_day(v: str | int) -> int:
    if isinstance(v, int):
        if 1 <= v <= 7:
            return v
        raise ValueError("day_of_week debe ser 1..7")
    key = str(v).strip().lower()
    if key in DAY_ALIASES:
        return DAY_ALIASES[key]
    if key.isdigit() and 1 <= int(key) <= 7:
        return int(key)
    raise ValueError(f"day_of_week inválido: {v!r}")


def _read_csv(fp: Path) -> list[dict]:
    with fp.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return [dict(row) for row in reader]


def _read_xlsx(fp: Path, sheet: str | None) -> list[dict]:
    try:
        import openpyxl
    except Exception as e:
        raise CommandError("Para XLSX necesitas instalar openpyxl.") from e

    wb = openpyxl.load_workbook(fp, data_only=True)
    ws = wb[sheet] if sheet else wb.active
    rows = list(ws.iter_rows(values_only=True))
    headers = [str(h).strip() for h in rows[0]]
    out: list[dict] = []
    for r in rows[1:]:
        out.append({headers[i]: r[i] for i in range(len(headers))})
    return out


def _norm(s: object | None) -> str:
    return "" if s is None else str(s).strip()


def _as_int(value: object | None) -> Optional[int]:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    try:
        return int(float(s))
    except Exception:
        return None


def _rows_to_models(rows: Iterable[dict]) -> list[RowIn]:
    out: list[RowIn] = []
    for idx, r in enumerate(rows, start=2):
        try:
            period_id = int(_as_int(r.get("period") or r.get("period_id") or r.get("Periodo") or 0) or 0)
            if period_id <= 0:
                raise ValueError("period/period_id requerido")

            dow = _parse_day(r.get("day_of_week") or r.get("dia") or r.get("Día") or r.get("dow") or "")

            block_code = _norm(r.get("block_code") or r.get("bloque") or r.get("Bloque"))
            block_id = _as_int(r.get("block_id"))

            cs_id = _as_int(r.get("course_subject") or r.get("course_subject_id") or r.get("cs_id"))
            if not cs_id:
                raise ValueError("course_subject_id requerido")

            teacher_id = _as_int(r.get("teacher") or r.get("teacher_id") or r.get("docente"))
            room_code = _norm(r.get("room_code") or r.get("sala") or r.get("Sala"))
            room_id = _as_int(r.get("room") or r.get("room_id"))
            notes = _norm(r.get("notes") or r.get("comentarios") or r.get("Notas"))

            out.append(
                RowIn(
                    period_id=period_id,
                    day_of_week=dow,
                    block_code=block_code or None,
                    block_id=block_id,
                    course_subject_id=int(cs_id),
                    teacher_id=teacher_id,
                    room_code=room_code or None,
                    room_id=room_id,
                    notes=notes,
                )
            )
        except Exception as e:
            raise CommandError(f"Error en fila {idx}: {e}") from e
    return out


def _resolve_block(row: RowIn) -> BlockDefinition:
    if row.block_id:
        try:
            return BlockDefinition.objects.get(id=row.block_id)
        except BlockDefinition.DoesNotExist:
            raise CommandError(f"BlockDefinition id={row.block_id} no existe.")
    if row.block_code:
        b = BlockDefinition.objects.filter(code=row.block_code).first()
        if not b:
            raise CommandError(f"BlockDefinition code={row.block_code!r} no existe.")
        return b
    raise CommandError("Debes indicar block_id o block_code en cada fila.")


def _resolve_room(row: RowIn) -> Room | None:
    if row.room_id:
        return Room.objects.filter(id=row.room_id).first()
    if row.room_code:
        return Room.objects.filter(code=row.room_code).first()
    return None


class Command(BaseCommand):
    help = "Importa horario desde CSV/XLSX. Columnas sugeridas: period_id, day_of_week, block_code|block_id, course_subject_id, teacher_id?, room_code|room_id?, notes?"

    def add_arguments(self, parser):
        parser.add_argument("--file", required=True, help="Ruta del CSV/XLSX")
        parser.add_argument("--sheet", help="Nombre de hoja (XLSX)")
        parser.add_argument("--mode", choices=["append", "replace", "upsert"], default="upsert",
                            help="append: agrega; replace: borra período(s) e inserta; upsert: sustituye si existe misma clave (period, dow, block, cs)")
        parser.add_argument("--dry-run", action="store_true", help="No guarda cambios")
        parser.add_argument("--period", type=int, action="append",
                            help="Si usas replace, period_id(s) a limpiar antes de importar. Si omites, se infiere de los datos.")

    def handle(self, *args, **opts):
        path = Path(opts["file"])
        if not path.exists():
            raise CommandError(f"Archivo no encontrado: {path}")

        ext = path.suffix.lower()
        if ext in (".xlsx", ".xlsm", ".xltx", ".xltm"):
            rows = _read_xlsx(path, sheet=opts.get("sheet"))
        elif ext in (".csv",):
            rows = _read_csv(path)
        else:
            raise CommandError("Extensión no soportada. Usa .csv o .xlsx")

        parsed = _rows_to_models(rows)

        resolved: list[tuple[RowIn, BlockDefinition, Room | None]] = []
        for r in parsed:
            b = _resolve_block(r)
            rm = _resolve_room(r)
            resolved.append((r, b, rm))

        periods_in_file = sorted(set(r.period_id for r, _, _ in resolved))
        mode = opts["mode"]
        dry = bool(opts["dry_run"])

        with transaction.atomic():
            if mode == "replace":
                target_periods = opts.get("period") or periods_in_file
                for pid in target_periods:
                    TimetableEntry.objects.filter(period_id=pid).delete()
                self.stdout.write(self.style.WARNING(f"REPLACE: limpiados períodos {target_periods}"))

            created, updated = 0, 0
            for r, b, rm in resolved:
                key = dict(period_id=r.period_id, day_of_week=r.day_of_week, block_id=b.id, course_subject_id=r.course_subject_id)
                defaults = dict(teacher_id=r.teacher_id, room_id=getattr(rm, "id", None), notes=r.notes, is_active=True)
                if mode == "append":
                    TimetableEntry.objects.create(**key, **defaults)
                    created += 1
                elif mode == "replace":
                    TimetableEntry.objects.create(**key, **defaults)
                    created += 1
                else: 
                    obj, was_created = TimetableEntry.objects.update_or_create(defaults=defaults, **key)
                    created += int(was_created)
                    updated += int(not was_created)

            if dry:
                raise transaction.TransactionManagementError("Dry-run: se revierte la transacción.")

        self.stdout.write(self.style.SUCCESS(
            f"Importación OK. created={created} updated={updated} periods={periods_in_file}"
        ))
