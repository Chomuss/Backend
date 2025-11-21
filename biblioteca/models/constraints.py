from __future__ import annotations

from django.db import models
from django.db.models import Q, F

# ======================================================
# Conjuntos de valores
# ======================================================
COPY_STATUSES = ("AVAILABLE", "LOANED", "RESERVED", "LOST", "DAMAGED", "MAINTENANCE")
READER_STATUSES = ("ACTIVE", "SUSPENDED")
LOAN_STATUSES = ("ACTIVE", "RETURNED", "OVERDUE", "CANCELLED")
RESERVATION_STATUSES = ("PENDING", "FULFILLED", "CANCELLED", "EXPIRED")
FINETX_DIRS = ("DEBIT", "CREDIT")

# ======================================================
# Book
# ======================================================
BOOK_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_libbook_year_reasonable",
        check=Q(published_year__isnull=True) | (Q(published_year__gte=1800) & Q(published_year__lte=2100)),
    ),
    models.CheckConstraint(
        name="ck_libbook_pages_nonneg",
        check=Q(pages__isnull=True) | Q(pages__gte=0),
    ),
]
BOOK_INDEXES = [
    models.Index(fields=["title"], name="ix_libbook_title"),
    models.Index(fields=["copies_available_cache"], name="ix_libbook_avail"),
]

# ======================================================
# BookCopy
# ======================================================
COPY_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_libcopy_status_valid",
        check=Q(status__in=COPY_STATUSES),
    ),
    models.CheckConstraint(
        name="ck_libcopy_price_nonneg",
        check=Q(purchase_price__gte=0),
    ),
]
COPY_INDEXES = [
    models.Index(fields=["book"], name="ix_libcopy_book"),
    models.Index(fields=["status"], name="ix_libcopy_status"),
    models.Index(fields=["location"], name="ix_libcopy_location"),
]

# ======================================================
# Reader
# ======================================================
READER_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_libreader_status_valid",
        check=Q(status__in=READER_STATUSES),
    ),
    models.CheckConstraint(
        name="ck_libreader_fines_nonneg",
        check=Q(fines_balance__gte=0),
    ),
]
READER_INDEXES = [
    models.Index(fields=["status"], name="ix_libreader_status"),
    models.Index(fields=["full_name"], name="ix_libreader_name"),
]

# ======================================================
# CirculationPolicy
# ======================================================
POLICY_CONSTRAINTS = [
    models.CheckConstraint(name="ck_libpolicy_max_active_loans_ge0", check=Q(max_active_loans__gte=0)),
    models.CheckConstraint(name="ck_libpolicy_loan_days_ge0", check=Q(loan_days__gte=0)),
    models.CheckConstraint(name="ck_libpolicy_max_renewals_ge0", check=Q(max_renewals__gte=0)),
    models.CheckConstraint(name="ck_libpolicy_fine_per_day_ge0", check=Q(fine_per_day__gte=0)),
    models.CheckConstraint(name="ck_libpolicy_max_fine_per_loan_ge0", check=Q(max_fine_per_loan__gte=0)),
]
POLICY_INDEXES = [
    models.Index(fields=["name"], name="ix_libpolicy_name"),
]

# ======================================================
# Loan
# ======================================================
LOAN_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_libloan_status_valid",
        check=Q(status__in=LOAN_STATUSES),
    ),
    models.CheckConstraint(
        name="ck_libloan_due_ge_start",
        check=Q(due_date__isnull=True) | Q(due_date__gte=F("start_date")),
    ),
    models.CheckConstraint(
        name="ck_libloan_returned_status_match",
        check=(Q(returned_at__isnull=True) & ~Q(status="RETURNED")) | (Q(returned_at__isnull=False) & Q(status="RETURNED")),
    ),
]
LOAN_UNIQUE_ACTIVE_COPY = models.UniqueConstraint(
    fields=["copy"],
    condition=Q(status__in=("ACTIVE", "OVERDUE")),
    name="uq_libloan_active_per_copy",
)
LOAN_INDEXES = [
    models.Index(fields=["reader"], name="ix_libloan_reader"),
    models.Index(fields=["copy"], name="ix_libloan_copy"),
    models.Index(fields=["status", "due_date"], name="ix_libloan_status_due"),
]

# ======================================================
# Reservation
# ======================================================
RESERVATION_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_libreservation_status_valid",
        check=Q(status__in=RESERVATION_STATUSES),
    ),
    models.CheckConstraint(
        name="ck_libreservation_exp_ge_placed",
        check=Q(expires_at__isnull=True) | Q(expires_at__gte=F("placed_at")),
    ),
    models.CheckConstraint(
        name="ck_libreservation_queue_pos_ge1",
        check=Q(queue_position__gte=1),
    ),
]
RESERVATION_INDEXES = [
    models.Index(fields=["book", "queue_position"], name="ix_libreservation_book_queue"),
    models.Index(fields=["reader"], name="ix_libreservation_reader"),
    models.Index(fields=["status"], name="ix_libreservation_status"),
]

# ======================================================
# FineTransaction
# ======================================================
FINETX_CONSTRAINTS = [
    models.CheckConstraint(
        name="ck_libfinetx_amount_pos",
        check=Q(amount__gt=0),
    ),
    models.CheckConstraint(
        name="ck_libfinetx_dir_valid",
        check=Q(direction__in=FINETX_DIRS),
    ),
    models.CheckConstraint(
        name="ck_libfinetx_recorded_ge_created",
        check=Q(recorded_at__gte=F("created_at")),
    ),
]
FINETX_INDEXES = [
    models.Index(fields=["reader"], name="ix_libfinetx_reader"),
    models.Index(fields=["recorded_at"], name="ix_libfinetx_when"),
    models.Index(fields=["direction"], name="ix_libfinetx_dir"),
]
