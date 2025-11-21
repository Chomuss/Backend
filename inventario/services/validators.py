from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from ..models.constraints import (
    UOMS,
    LOCATION_KINDS,
    ITEM_STATUSES,
    MOVE_TYPES,
    MOVE_STATUSES,
    RESERVATION_STATUSES,
    COUNT_STATUSES,
)


@dataclass
class ValidationResult:
    ok: bool
    detail: str = ""


def _is_pos(value) -> bool:
    try:
        return Decimal(str(value)) > 0
    except Exception:
        return False


def validate_item_payload(*, sku: str, name: str, uom: str, status: str,
                          reorder_point: Optional[Decimal] = None, min_stock: Optional[Decimal] = None) -> ValidationResult:
    if not (sku or "").strip():
        return ValidationResult(False, "SKU es obligatorio.")
    if not (name or "").strip():
        return ValidationResult(False, "Nombre es obligatorio.")
    if uom not in UOMS:
        return ValidationResult(False, "Unidad de medida inválida.")
    if status not in ITEM_STATUSES:
        return ValidationResult(False, "Estado de ítem inválido.")
    try:
        if reorder_point is not None and Decimal(reorder_point) < 0:
            return ValidationResult(False, "reorder_point debe ser >= 0.")
        if min_stock is not None and Decimal(min_stock) < 0:
            return ValidationResult(False, "min_stock debe ser >= 0.")
    except Exception:
        return ValidationResult(False, "Valores numéricos inválidos en inventario mínimo.")
    return ValidationResult(True)


def validate_location_payload(*, code: str, name: str, kind: str) -> ValidationResult:
    if not (code or "").strip():
        return ValidationResult(False, "Código de ubicación es obligatorio.")
    if not (name or "").strip():
        return ValidationResult(False, "Nombre de ubicación es obligatorio.")
    if kind not in LOCATION_KINDS:
        return ValidationResult(False, "Tipo de ubicación inválido.")
    return ValidationResult(True)


def validate_move_payload(*, type: str, status: str, quantity, from_location_id: int | None, to_location_id: int | None) -> ValidationResult:
    if type not in MOVE_TYPES:
        return ValidationResult(False, "Tipo de movimiento inválido.")
    if status not in MOVE_STATUSES:
        return ValidationResult(False, "Estado de movimiento inválido.")
    if not _is_pos(quantity):
        return ValidationResult(False, "quantity debe ser > 0.")

    if type == "IN" and not to_location_id:
        return ValidationResult(False, "IN requiere to_location.")
    if type == "OUT" and not from_location_id:
        return ValidationResult(False, "OUT requiere from_location.")
    if type == "INTERNAL" and (not from_location_id or not to_location_id):
        return ValidationResult(False, "INTERNAL requiere from_location y to_location.")
    if type == "ADJUSTMENT":
        if bool(from_location_id) == bool(to_location_id):
            return ValidationResult(False, "ADJUSTMENT requiere solo from_location (disminuye) o solo to_location (aumenta).")
    return ValidationResult(True)


def validate_reservation_payload(*, quantity, status: str) -> ValidationResult:
    if status not in RESERVATION_STATUSES:
        return ValidationResult(False, "Estado de reserva inválido.")
    if not _is_pos(quantity):
        return ValidationResult(False, "quantity debe ser > 0.")
    return ValidationResult(True)


def validate_count_payload(*, status: str) -> ValidationResult:
    if status not in COUNT_STATUSES:
        return ValidationResult(False, "Estado de conteo inválido.")
    return ValidationResult(True)


def validate_count_line(*, system_qty, counted_qty) -> ValidationResult:
    try:
        s = Decimal(system_qty)
        c = Decimal(counted_qty)
    except Exception:
        return ValidationResult(False, "Cantidades inválidas en línea de conteo.")
    if s < 0 or c < 0:
        return ValidationResult(False, "Las cantidades deben ser >= 0.")
    return ValidationResult(True)
