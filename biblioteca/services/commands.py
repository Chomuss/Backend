from __future__ import annotations

from decimal import Decimal
from typing import Optional

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from ..models.domain import (
    Book,
    BookCopy,
    CirculationPolicy,
    Reader,
    Loan,
    Reservation,
    FineTransaction,
)
from ..models.constraints import COPY_STATUSES
from .validators import (
    CommandResult,
    validate_isbn13,
    validate_copy_status,
    validate_can_borrow,
    validate_copy_available,
    get_effective_policy,
    compute_due_date,
    validate_renewal,
    validate_reservation,
    validate_positive_amount,
)


# ======================================================
# Libros y copias
# ======================================================
@transaction.atomic
def upsert_book(*, isbn13: str, title: str, **kwargs) -> CommandResult:
    v = validate_isbn13(isbn13)
    if not v.ok:
        return v
    obj, created = Book.objects.update_or_create(
        isbn13=v.data, defaults={"title": title, **kwargs}
    )
    return CommandResult.success(obj)


@transaction.atomic
def add_copy(*, book_id: int, barcode: str, status: str = "AVAILABLE", **kwargs) -> CommandResult:
    if status not in COPY_STATUSES:
        return CommandResult.fail("Estado de copia inválido.")
    try:
        book = Book.objects.get(id=book_id)
    except Book.DoesNotExist:
        return CommandResult.fail("Libro no encontrado.")
    copy = BookCopy.objects.create(book=book, barcode=barcode, status=status, **kwargs)
    book.recompute_copy_caches()
    return CommandResult.success(copy)


@transaction.atomic
def set_copy_status(*, copy_id: int, status: str) -> CommandResult:
    v = validate_copy_status(status)
    if not v.ok:
        return v
    try:
        copy = BookCopy.objects.select_related("book").select_for_update().get(id=copy_id)
    except BookCopy.DoesNotExist:
        return CommandResult.fail("Copia no encontrada.")
    copy.set_status(status)
    return CommandResult.success(copy)


@transaction.atomic
def recompute_book_caches(*, book_id: int) -> CommandResult:
    try:
        book = Book.objects.get(id=book_id)
    except Book.DoesNotExist:
        return CommandResult.fail("Libro no encontrado.")
    book.recompute_copy_caches()
    return CommandResult.success({"available": book.copies_available_cache, "total": book.copies_total_cache})


# ======================================================
# Lectores
# ======================================================
@transaction.atomic
def register_reader(*, full_name: str, email: str = "", phone: str = "", policy_id: Optional[int] = None) -> CommandResult:
    policy = None
    if policy_id:
        try:
            policy = CirculationPolicy.objects.get(id=policy_id)
        except CirculationPolicy.DoesNotExist:
            return CommandResult.fail("Política no encontrada.")
    reader = Reader.objects.create(full_name=full_name, email=email, phone=phone, policy=policy, status="ACTIVE")
    return CommandResult.success(reader)


# ======================================================
# Préstamos
# ======================================================
@transaction.atomic
def create_loan(*, copy_id: int, reader_id: int, due_date: Optional[timezone.datetime.date] = None) -> CommandResult:
    try:
        copy = BookCopy.objects.select_related("book").select_for_update().get(id=copy_id)
    except BookCopy.DoesNotExist:
        return CommandResult.fail("Copia no encontrada.")
    try:
        reader = Reader.objects.select_related("policy").select_for_update().get(id=reader_id)
    except Reader.DoesNotExist:
        return CommandResult.fail("Lector no encontrado.")

    # Validaciones
    if not validate_copy_available(copy).ok:
        return CommandResult.fail("La copia no está disponible.")
    policy = get_effective_policy(reader)
    v = validate_can_borrow(reader=reader, policy=policy)
    if not v.ok:
        return v

    # Fechas
    _due = due_date or (compute_due_date(policy=policy) if policy else None)

    # Crear préstamo
    loan = Loan.objects.create(
        copy=copy,
        book=copy.book,
        reader=reader,
        due_date=_due,
        status="ACTIVE",
    )
    # Estado de copia
    copy.set_status("LOANED")

    return CommandResult.success(loan)


@transaction.atomic
def return_loan(*, loan_id: int) -> CommandResult:
    try:
        loan = (
            Loan.objects.select_related("copy", "book", "reader")
            .select_for_update()
            .get(id=loan_id)
        )
    except Loan.DoesNotExist:
        return CommandResult.fail("Préstamo no encontrado.")

    if loan.status == "RETURNED":
        return CommandResult.success(loan)

    # Marcar devuelto y liberar copia
    loan.mark_returned()
    return CommandResult.success(loan)


@transaction.atomic
def renew_loan(*, loan_id: int) -> CommandResult:
    try:
        loan = Loan.objects.select_related("reader__policy").select_for_update().get(id=loan_id)
    except Loan.DoesNotExist:
        return CommandResult.fail("Préstamo no encontrado.")

    policy = get_effective_policy(loan.reader)
    if not policy:
        return CommandResult.fail("No hay política de circulación aplicable.")
    v = validate_renewal(loan=loan, policy=policy)
    if not v.ok:
        return v

    new_due = compute_due_date(policy=policy, start_date=loan.due_date or timezone.localdate())
    loan.due_date = new_due
    loan.renewals_used = F("renewals_used") + 1
    loan.save(update_fields=["due_date", "renewals_used", "updated_at"])
    loan.refresh_from_db()
    return CommandResult.success(loan)


# ======================================================
# Reservas
# ======================================================
@transaction.atomic
def place_reservation(*, book_id: int, reader_id: int, expires_at: Optional[timezone.datetime] = None) -> CommandResult:
    try:
        book = Book.objects.get(id=book_id)
    except Book.DoesNotExist:
        return CommandResult.fail("Libro no encontrado.")
    try:
        reader = Reader.objects.select_related("policy").get(id=reader_id)
    except Reader.DoesNotExist:
        return CommandResult.fail("Lector no encontrado.")

    v = validate_reservation(book=book, reader=reader, policy=get_effective_policy(reader))
    if not v.ok:
        return v

    last_pos = (
        Reservation.objects.filter(book=book, status="PENDING")
        .order_by("-queue_position")
        .values_list("queue_position", flat=True)
        .first()
        or 0
    )
    res = Reservation.objects.create(
        book=book,
        reader=reader,
        status="PENDING",
        queue_position=last_pos + 1,
        expires_at=expires_at,
    )
    return CommandResult.success(res)


@transaction.atomic
def cancel_reservation(*, reservation_id: int) -> CommandResult:
    try:
        res = Reservation.objects.select_for_update().get(id=reservation_id)
    except Reservation.DoesNotExist:
        return CommandResult.fail("Reserva no encontrada.")
    if res.status != "PENDING":
        return CommandResult.fail("Sólo se pueden cancelar reservas pendientes.")

    res.status = "CANCELLED"
    res.save(update_fields=["status", "updated_at"])
    _compact_reservation_queue(book_id=res.book_id)
    return CommandResult.success(res)


@transaction.atomic
def fulfill_reservation(*, reservation_id: int, copy_id: Optional[int] = None) -> CommandResult:
    """
    Intenta satisfacer una reserva creando un préstamo con una copia disponible.
    Si no se indica copy_id, toma la primera disponible.
    """
    try:
        res = Reservation.objects.select_related("book", "reader__policy").select_for_update().get(id=reservation_id)
    except Reservation.DoesNotExist:
        return CommandResult.fail("Reserva no encontrada.")

    if res.status != "PENDING":
        return CommandResult.fail("La reserva no está pendiente.")

    if copy_id:
        try:
            copy = BookCopy.objects.select_for_update().get(id=copy_id, book_id=res.book_id)
        except BookCopy.DoesNotExist:
            return CommandResult.fail("Copia indicada no encontrada o no pertenece al libro.")
    else:
        copy = (
            BookCopy.objects.select_for_update()
            .filter(book_id=res.book_id, status="AVAILABLE")
            .order_by("id")
            .first()
        )
        if not copy:
            return CommandResult.fail("No hay copias disponibles para satisfacer la reserva.")

    # Crear préstamo
    loan_res = create_loan(copy_id=copy.id, reader_id=res.reader_id)
    if not loan_res.ok:
        return loan_res
    loan = loan_res.data

    # Marcar reserva
    res.status = "FULFILLED"
    res.fulfilled_by_loan = loan
    res.save(update_fields=["status", "fulfilled_by_loan", "updated_at"])

    _compact_reservation_queue(book_id=res.book_id)
    return CommandResult.success({"reservation": res, "loan": loan})


def _compact_reservation_queue(*, book_id: int):
    """
    Reasigna posiciones de cola consecutivas para PENDING.
    """
    pending = list(Reservation.objects.filter(book_id=book_id, status="PENDING").order_by("placed_at", "id"))
    for idx, r in enumerate(pending, start=1):
        if r.queue_position != idx:
            Reservation.objects.filter(id=r.id).update(queue_position=idx)


# ======================================================
# Multas
# ======================================================
@transaction.atomic
def accrue_overdue_fines(*, loan_id: int) -> CommandResult:
    """
    Calcula multa esperada y genera DEBIT por la diferencia contra loan.fine_accrued.
    Actualiza saldo del lector.
    """
    try:
        loan = Loan.objects.select_related("reader__policy").select_for_update().get(id=loan_id)
    except Loan.DoesNotExist:
        return CommandResult.fail("Préstamo no encontrado.")

    policy = loan.reader.policy
    expected = loan.compute_fine(policy=policy)
    delta = expected - loan.fine_accrued
    if delta <= 0:
        return CommandResult.success({"accrued": loan.fine_accrued, "expected": expected, "delta": Decimal("0.00")})

    FineTransaction.objects.create(
        reader=loan.reader,
        loan=loan,
        amount=delta,
        direction="DEBIT",
        reason="Multa por atraso",
        recorded_at=timezone.now(),
    )
    loan.fine_accrued = expected
    loan.save(update_fields=["fine_accrued", "updated_at"])
    Reader.objects.filter(id=loan.reader_id).update(fines_balance=F("fines_balance") + delta)

    return CommandResult.success({"accrued": expected, "delta": delta})


@transaction.atomic
def record_payment(*, reader_id: int, amount: Decimal, reason: str = "Pago de multa") -> CommandResult:
    v = validate_positive_amount(amount)
    if not v.ok:
        return v
    try:
        reader = Reader.objects.select_for_update().get(id=reader_id)
    except Reader.DoesNotExist:
        return CommandResult.fail("Lector no encontrado.")

    FineTransaction.objects.create(
        reader=reader,
        amount=Decimal(amount),
        direction="CREDIT",
        reason=reason,
        recorded_at=timezone.now(),
    )
    Reader.objects.filter(id=reader_id).update(fines_balance=F("fines_balance") - Decimal(amount))
    reader.refresh_from_db(fields=["fines_balance"])
    return CommandResult.success({"balance": reader.fines_balance})
