from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from django.utils import timezone

from ..models.domain import (
    Book,
    BookCopy,
    Reader,
    CirculationPolicy,
    Loan,
    Reservation,
)
from ..models.constraints import (
    COPY_STATUSES,
    READER_STATUSES,
    LOAN_STATUSES,
    RESERVATION_STATUSES,
)


@dataclass(slots=True)
class CommandResult:
    ok: bool
    data: object | None = None
    detail: str | None = None

    @classmethod
    def success(cls, data: object | None = None) -> "CommandResult":
        return cls(ok=True, data=data)

    @classmethod
    def fail(cls, detail: str) -> "CommandResult":
        return cls(ok=False, detail=detail)


# ======================================================
# Validaciones primitivas
# ======================================================
def validate_isbn13(isbn: str) -> CommandResult:
    v = (isbn or "").replace("-", "").strip()
    if len(v) != 13 or not v.isdigit():
        return CommandResult.fail("ISBN-13 inválido (debe contener 13 dígitos).")
    return CommandResult.success(v)


def validate_copy_status(value: str) -> CommandResult:
    return CommandResult.success() if value in COPY_STATUSES else CommandResult.fail("Estado de copia inválido.")


def validate_reader_status(value: str) -> CommandResult:
    return CommandResult.success() if value in READER_STATUSES else CommandResult.fail("Estado de lector inválido.")


def validate_loan_status(value: str) -> CommandResult:
    return CommandResult.success() if value in LOAN_STATUSES else CommandResult.fail("Estado de préstamo inválido.")


def validate_reservation_status(value: str) -> CommandResult:
    return CommandResult.success() if value in RESERVATION_STATUSES else CommandResult.fail("Estado de reserva inválido.")


# ======================================================
# Reglas de circulación
# ======================================================
def get_effective_policy(reader: Reader, fallback: Optional[CirculationPolicy] = None) -> CirculationPolicy | None:
    """
    Política efectiva: la del lector; si no existe, fallback; si nada, None.
    """
    return reader.policy or fallback


def validate_can_borrow(*, reader: Reader, policy: Optional[CirculationPolicy]) -> CommandResult:
    if reader.status != "ACTIVE":
        return CommandResult.fail("El lector no está activo.")
    if reader.blocked_until and reader.blocked_until > timezone.localdate():
        return CommandResult.fail(f"El lector está bloqueado hasta {reader.blocked_until:%Y-%m-%d}.")
    if not policy:
        return CommandResult.fail("No hay política de circulación aplicable.")
    active_count = reader.loans.filter(status__in=("ACTIVE", "OVERDUE")).count()
    if active_count >= policy.max_active_loans:
        return CommandResult.fail("Se alcanzó el máximo de préstamos activos permitidos.")
    return CommandResult.success()


def validate_copy_available(copy: BookCopy) -> CommandResult:
    if copy.status not in ("AVAILABLE",):
        return CommandResult.fail("La copia no está disponible para préstamo.")
    return CommandResult.success()


def compute_due_date(*, policy: CirculationPolicy, start_date=None):
    start = start_date or timezone.localdate()
    if policy.loan_days <= 0:
        return None
    return start + timezone.timedelta(days=policy.loan_days)


def validate_renewal(*, loan: Loan, policy: CirculationPolicy) -> CommandResult:
    if loan.status not in ("ACTIVE", "OVERDUE"):
        return CommandResult.fail("El préstamo no está activo.")
    if loan.renewals_used >= policy.max_renewals:
        return CommandResult.fail("Se alcanzó el máximo de renovaciones permitido.")
    return CommandResult.success()


def validate_reservation(*, book: Book, reader: Reader, policy: Optional[CirculationPolicy]) -> CommandResult:
    if policy and not policy.allow_reservations:
        return CommandResult.fail("La política no permite reservas.")
    # Ya tiene reserva pendiente del mismo libro
    exists = Reservation.objects.filter(book=book, reader=reader, status="PENDING").exists()
    if exists:
        return CommandResult.fail("El lector ya tiene una reserva pendiente para este libro.")
    return CommandResult.success()


def validate_positive_amount(amount: Decimal) -> CommandResult:
    try:
        if Decimal(amount) <= 0:
            return CommandResult.fail("El monto debe ser positivo.")
    except Exception:
        return CommandResult.fail("Monto inválido.")
    return CommandResult.success()
