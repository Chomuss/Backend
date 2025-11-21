from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction
from django.utils import timezone

from ...models.domain import Loan, BookCopy


def _fine_per_day() -> Decimal:
    val = getattr(settings, "BIBLIO_FINE_PER_DAY", "0")
    try:
        return Decimal(str(val))
    except Exception:
        return Decimal("0")


def _days_overdue(due_date) -> int:
    if not due_date:
        return 0
    today = timezone.localdate()
    if due_date < today:
        return (today - due_date).days
    return 0


class Command(BaseCommand):
    help = (
        "Reconcilia inconsistencias entre préstamos y copias:\n"
        "- Copias LOANED sin préstamo activo → AVAILABLE\n"
        "- Copias AVAILABLE con préstamo activo → LOANED\n"
        "- Recalcula fine_accrued para préstamos activos vencidos\n"
        "No registra asientos contables; solo ajusta campos del préstamo/copia."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--fix", action="store_true", help="Aplica correcciones (por defecto solo reporta).")
        parser.add_argument("--dry-run", action="store_true", help="Simula sin escribir cambios.")
        parser.add_argument("--max", type=int, default=5000, help="Máximo de filas a procesar por tipo (5000).")

    @transaction.atomic
    def handle(self, *args, **opts):
        do_fix = bool(opts["fix"])
        dry_run = bool(opts["dry_run"])
        limit = int(opts["max"])
        today = timezone.localdate()

        # 1) Copias LOANED sin préstamo activo
        copies_loaned = BookCopy.objects.filter(status="LOANED")[:limit]
        mis_loaned = []
        for c in copies_loaned:
            active = Loan.objects.filter(copy_id=c.id, status="ACTIVE").exists()
            if not active:
                mis_loaned.append(c.id)

        # 2) Copias AVAILABLE con préstamo activo
        copies_av = BookCopy.objects.filter(status="AVAILABLE")[:limit]
        mis_available = []
        for c in copies_av:
            active = Loan.objects.filter(copy_id=c.id, status="ACTIVE").exists()
            if active:
                mis_available.append(c.id)

        # 3) Recalcular fines de préstamos activos vencidos
        active_loans = Loan.objects.filter(status="ACTIVE").select_related("book")[:limit]
        fine_day = _fine_per_day()
        adjusted_fines = 0
        to_adjust: list[tuple[int, Decimal]] = []
        for lo in active_loans:
            d = _days_overdue(lo.due_date)
            if d > 0 and fine_day > 0:
                amount = fine_day * d
                if lo.fine_accrued != amount:
                    to_adjust.append((lo.id, amount))
                    adjusted_fines += 1

        self.stdout.write(self.style.WARNING("=== RECONCILIACIÓN (solo informe) ===") if not do_fix else self.style.WARNING("=== RECONCILIACIÓN (APLICANDO) ==="))
        self.stdout.write(f"Copias LOANED sin préstamo activo: {len(mis_loaned)}")
        self.stdout.write(f"Copias AVAILABLE con préstamo activo: {len(mis_available)}")
        self.stdout.write(f"Préstamos activos con multa a ajustar: {adjusted_fines} (multa/día={fine_day})")

        if not do_fix or dry_run:
            if dry_run:
                self.stdout.write(self.style.WARNING("DRY-RUN activo. No se realizaron cambios."))
            return

        # Aplicar cambios
        BookCopy.objects.filter(id__in=mis_loaned).update(status="AVAILABLE", updated_at=timezone.now())
        BookCopy.objects.filter(id__in=mis_available).update(status="LOANED", updated_at=timezone.now())
        for loan_id, amount in to_adjust:
            Loan.objects.filter(id=loan_id).update(fine_accrued=amount, updated_at=timezone.now())

        self.stdout.write(self.style.SUCCESS("Correcciones aplicadas."))
