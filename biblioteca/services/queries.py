from __future__ import annotations

from typing import Optional

from django.db.models import Count, Sum, Case, When
from django.db.models.functions import TruncMonth

from ..models.domain import Loan, FineTransaction, BookCopy


def loans_by_month(*, year: int):
    """
    Devuelve un queryset agregado: total de préstamos por mes del año dado.
    """
    return (
        Loan.objects.filter(created_at__year=year)
        .annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(total=Count("id"))
        .order_by("month")
    )


def fines_summary(*, year: Optional[int] = None):
    qs = FineTransaction.objects.all()
    if year:
        qs = qs.filter(recorded_at__year=year)
    return qs.aggregate(
        debits=Sum(Case(When(direction="DEBIT", then="amount"), default=0)),
        credits=Sum(Case(When(direction="CREDIT", then="amount"), default=0)),
    )


def inventory_status_breakdown():
    return (
        BookCopy.objects.values("status")
        .annotate(total=Count("id"))
        .order_by("-total")
    )


def loan_kpis():
    """
    KPI rápidos: activos, atrasados, devueltos en el último mes.
    """
    from django.utils import timezone

    today = timezone.now().date()
    month_ago = today.replace(day=1)
    return {
        "active": Loan.objects.filter(status__in=("ACTIVE", "OVERDUE")).count(),
        "overdue": Loan.objects.filter(status__in=("ACTIVE", "OVERDUE"), due_date__lt=today).count(),
        "returned_last_month": Loan.objects.filter(status="RETURNED", returned_at__date__gte=month_ago).count(),
    }
