from __future__ import annotations

from decimal import Decimal

from django.db.models import F
from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from .managers import (
    BookManager,
    BookCopyManager,
    ReaderManager,
    LoanManager,
    ReservationManager,
    FineTxManager,
)
from .constraints import (
    BOOK_CONSTRAINTS,
    BOOK_INDEXES,
    COPY_CONSTRAINTS,
    COPY_INDEXES,
    READER_CONSTRAINTS,
    READER_INDEXES,
    POLICY_CONSTRAINTS,
    POLICY_INDEXES,
    LOAN_CONSTRAINTS,
    LOAN_INDEXES,
    LOAN_UNIQUE_ACTIVE_COPY,
    RESERVATION_CONSTRAINTS,
    RESERVATION_INDEXES,
    FINETX_CONSTRAINTS,
    FINETX_INDEXES,
    COPY_STATUSES,
    READER_STATUSES,
    LOAN_STATUSES,
    RESERVATION_STATUSES,
    FINETX_DIRS,
)


# ======================================================
# Utilidades base
# ======================================================
def now_dt():
    return timezone.now()


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


# ======================================================
# Catálogo básico
# ======================================================
class CategoryTag(TimeStampedModel):
    name = models.CharField("Nombre", max_length=80, unique=True)
    slug = models.SlugField("Slug", max_length=96, unique=True)
    active = models.BooleanField("Activa", default=True)

    class Meta:
        db_table = "lib_tag"
        verbose_name = "Etiqueta"
        verbose_name_plural = "Etiquetas"
        ordering = ("name",)
        indexes = [models.Index(fields=["active"], name="ix_libtag_active")]

    def __str__(self) -> str:
        return self.name


class Author(TimeStampedModel):
    full_name = models.CharField("Autor/a", max_length=140)
    slug = models.SlugField("Slug", max_length=160, unique=True)
    birth_year = models.PositiveSmallIntegerField("Año de nacimiento", null=True, blank=True)
    death_year = models.PositiveSmallIntegerField("Año de defunción", null=True, blank=True)
    country = models.CharField("País", max_length=80, blank=True, default="")

    class Meta:
        db_table = "lib_author"
        verbose_name = "Autor/a"
        verbose_name_plural = "Autores/as"
        ordering = ("full_name",)
        indexes = [models.Index(fields=["slug"], name="ix_libauthor_slug")]

    def __str__(self) -> str:
        return self.full_name


class Publisher(TimeStampedModel):
    name = models.CharField("Editorial", max_length=140, unique=True)
    slug = models.SlugField("Slug", max_length=160, unique=True)

    class Meta:
        db_table = "lib_publisher"
        verbose_name = "Editorial"
        verbose_name_plural = "Editoriales"
        ordering = ("name",)
        indexes = [models.Index(fields=["slug"], name="ix_libpublisher_slug")]

    def __str__(self) -> str:
        return self.name


# ======================================================
# Libro y copias físicas
# ======================================================
class Book(TimeStampedModel):
    isbn13 = models.CharField("ISBN-13", max_length=13, unique=True)
    isbn10 = models.CharField("ISBN-10", max_length=10, blank=True, default="")
    title = models.CharField("Título", max_length=240)
    subtitle = models.CharField("Subtítulo", max_length=240, blank=True, default="")
    language = models.CharField("Idioma", max_length=12, blank=True, default="es")
    published_year = models.PositiveSmallIntegerField("Año publicación", null=True, blank=True)
    pages = models.PositiveIntegerField("Páginas", null=True, blank=True)
    cover_url = models.URLField("Portada (URL)", blank=True, default="")
    description = models.TextField("Descripción", blank=True, default="")

    publisher = models.ForeignKey(
        Publisher, on_delete=models.SET_NULL, null=True, blank=True, related_name="books"
    )
    authors = models.ManyToManyField(Author, related_name="books", blank=True)
    categories = models.ManyToManyField(CategoryTag, related_name="books", blank=True)

    copies_total_cache = models.PositiveIntegerField("Copias totales (cache)", default=0)
    copies_available_cache = models.PositiveIntegerField("Copias disponibles (cache)", default=0)
    rating_avg = models.DecimalField("Rating promedio", max_digits=3, decimal_places=2, null=True, blank=True)

    objects = BookManager()

    class Meta:
        db_table = "lib_book"
        verbose_name = "Libro"
        verbose_name_plural = "Libros"
        ordering = ("title", "isbn13")
        constraints = BOOK_CONSTRAINTS
        indexes = BOOK_INDEXES

    def __str__(self) -> str:
        return f"{self.title} ({self.isbn13})"

    @property
    def available(self) -> int:
        return self.copies_available_cache

    def recompute_copy_caches(self):
        total = self.copies.count()
        available = self.copies.filter(status="AVAILABLE").count()
        self.copies_total_cache = total
        self.copies_available_cache = available
        self.save(update_fields=["copies_total_cache", "copies_available_cache", "updated_at"])


class BookCopy(TimeStampedModel):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="copies", verbose_name="Libro")
    barcode = models.CharField("Código de barras", max_length=32, unique=True)
    status = models.CharField(
        "Estado",
        max_length=16,
        default="AVAILABLE", 
    )
    location = models.CharField("Ubicación", max_length=120, blank=True, default="")
    acquired_at = models.DateField("Adquirida en", null=True, blank=True)
    purchase_price = models.DecimalField("Precio compra", max_digits=10, decimal_places=2, default=Decimal("0.00"))
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    objects = BookCopyManager()

    class Meta:
        db_table = "lib_copy"
        verbose_name = "Copia física"
        verbose_name_plural = "Copias físicas"
        ordering = ("book_id", "barcode")
        constraints = COPY_CONSTRAINTS
        indexes = COPY_INDEXES

    def __str__(self) -> str:
        return f"COPY#{self.id} {self.barcode} · {self.book.title}"

    def clean(self):
        if self.status not in COPY_STATUSES:
            from django.core.exceptions import ValidationError
            raise ValidationError("Estado de copia inválido.")

    def set_status(self, new_status: str):
        if new_status not in COPY_STATUSES:
            from django.core.exceptions import ValidationError
            raise ValidationError("Estado de copia inválido.")
        self.status = new_status
        self.save(update_fields=["status", "updated_at"])
        self.book.recompute_copy_caches()


# ======================================================
# Lectores y políticas de circulación
# ======================================================
class CirculationPolicy(TimeStampedModel):
    name = models.CharField("Nombre", max_length=80, unique=True)
    max_active_loans = models.PositiveSmallIntegerField("Máx. préstamos activos", default=3)
    loan_days = models.PositiveSmallIntegerField("Días de préstamo", default=14)
    max_renewals = models.PositiveSmallIntegerField("Máx. renovaciones", default=1)
    fine_per_day = models.DecimalField("Multa por día atraso", max_digits=8, decimal_places=2, default=Decimal("0.00"))
    max_fine_per_loan = models.DecimalField("Multa máx. por préstamo", max_digits=8, decimal_places=2, default=Decimal("0.00"))
    allow_reservations = models.BooleanField("Permite reservas", default=True)

    class Meta:
        db_table = "lib_policy"
        verbose_name = "Política de circulación"
        verbose_name_plural = "Políticas de circulación"
        ordering = ("name",)
        constraints = POLICY_CONSTRAINTS
        indexes = POLICY_INDEXES

    def __str__(self) -> str:
        return self.name


class Reader(TimeStampedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="library_reader"
    )
    full_name = models.CharField("Nombre completo", max_length=140)
    email = models.EmailField("Email", blank=True, default="")
    phone = models.CharField("Teléfono", max_length=40, blank=True, default="")
    status = models.CharField("Estado", max_length=12, default="ACTIVE")  # ACTIVE|SUSPENDED
    blocked_until = models.DateField("Bloqueado hasta", null=True, blank=True)
    notes = models.CharField("Notas", max_length=240, blank=True, default="")
    policy = models.ForeignKey(CirculationPolicy, on_delete=models.SET_NULL, null=True, blank=True, related_name="readers")
    fines_balance = models.DecimalField("Saldo de multas", max_digits=10, decimal_places=2, default=Decimal("0.00"))

    objects = ReaderManager()

    class Meta:
        db_table = "lib_reader"
        verbose_name = "Lector"
        verbose_name_plural = "Lectores"
        ordering = ("full_name", "id")
        constraints = READER_CONSTRAINTS
        indexes = READER_INDEXES

    def __str__(self) -> str:
        return self.full_name

    def clean(self):
        if self.status not in READER_STATUSES:
            from django.core.exceptions import ValidationError
            raise ValidationError("Estado de lector inválido.")

    def can_borrow(self) -> bool:
        if self.status != "ACTIVE":
            return False
        if self.blocked_until and self.blocked_until > timezone.localdate():
            return False
        return True


# ======================================================
# Préstamos / Reservas / Multas
# ======================================================
class Loan(TimeStampedModel):
    copy = models.ForeignKey("BookCopy", on_delete=models.PROTECT, related_name="loans", verbose_name="Copia")
    book = models.ForeignKey("Book", on_delete=models.PROTECT, related_name="loans", verbose_name="Libro")
    reader = models.ForeignKey("Reader", on_delete=models.PROTECT, related_name="loans", verbose_name="Lector")

    start_date = models.DateField("Inicio", default=timezone.localdate)
    due_date = models.DateField("Vence", null=True, blank=True)
    returned_at = models.DateTimeField("Devuelto en", null=True, blank=True)

    renewals_used = models.PositiveSmallIntegerField("Renovaciones usadas", default=0)
    status = models.CharField("Estado", max_length=12, default="ACTIVE")  # ACTIVE|RETURNED|OVERDUE|CANCELLED
    fine_accrued = models.DecimalField("Multa acumulada", max_digits=10, decimal_places=2, default=Decimal("0.00"))
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    objects = LoanManager()

    class Meta:
        db_table = "lib_loan"
        verbose_name = "Préstamo"
        verbose_name_plural = "Préstamos"
        ordering = ("-created_at",)
        constraints = LOAN_CONSTRAINTS + [LOAN_UNIQUE_ACTIVE_COPY]
        indexes = LOAN_INDEXES

    def __str__(self) -> str:
        return f"LOAN#{self.id} {self.book.title} → {self.reader.full_name}"

    def clean(self):
        if self.status not in LOAN_STATUSES:
            from django.core.exceptions import ValidationError
            raise ValidationError("Estado de préstamo inválido.")

    # ---- dominio ----
    def compute_fine(self, policy: CirculationPolicy | None = None) -> Decimal:
        if self.returned_at or not self.due_date:
            return Decimal("0.00")
        today = timezone.localdate()
        if today <= self.due_date:
            return Decimal("0.00")
        days = (today - self.due_date).days
        daily = (policy.fine_per_day if policy else Decimal("0.00"))
        total = daily * Decimal(days)
        cap = (policy.max_fine_per_loan if policy else None)
        return min(total, cap) if cap is not None and cap > 0 else total

    @transaction.atomic
    def mark_returned(self, *, actor=None):
        self.status = "RETURNED"
        self.returned_at = timezone.now()
        self.save(update_fields=["status", "returned_at", "updated_at"])
        self.copy.set_status("AVAILABLE")

    @transaction.atomic
    def mark_overdue(self):
        if self.status == "ACTIVE":
            self.status = "OVERDUE"
            self.save(update_fields=["status", "updated_at"])


class Reservation(TimeStampedModel):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="reservations", verbose_name="Libro")
    reader = models.ForeignKey(Reader, on_delete=models.CASCADE, related_name="reservations", verbose_name="Lector")
    placed_at = models.DateTimeField("Solicitada en", default=now_dt)
    status = models.CharField("Estado", max_length=12, default="PENDING")
    expires_at = models.DateTimeField("Expira en", null=True, blank=True)
    queue_position = models.PositiveIntegerField("Posición en cola", default=1)
    fulfilled_by_loan = models.ForeignKey(Loan, on_delete=models.SET_NULL, null=True, blank=True, related_name="reservation_fulfilled")

    objects = ReservationManager()

    class Meta:
        db_table = "lib_reservation"
        verbose_name = "Reserva"
        verbose_name_plural = "Reservas"
        ordering = ("book_id", "queue_position", "-placed_at")
        constraints = RESERVATION_CONSTRAINTS
        indexes = RESERVATION_INDEXES
        unique_together = (("book", "reader", "status"),)

    def __str__(self) -> str:
        return f"RES#{self.id} {self.book.title} · {self.reader.full_name}"

    def clean(self):
        if self.status not in RESERVATION_STATUSES:
            from django.core.exceptions import ValidationError
            raise ValidationError("Estado de reserva inválido.")


# ======================================================
# Multas (comprobante) — integra con FineTransaction
# ======================================================
class Fine(TimeStampedModel):
    reader = models.ForeignKey(Reader, on_delete=models.CASCADE, related_name="fines", verbose_name="Lector")
    loan = models.ForeignKey(Loan, on_delete=models.SET_NULL, null=True, blank=True, related_name="fines", verbose_name="Préstamo")
    amount = models.DecimalField("Monto", max_digits=10, decimal_places=2)
    paid_at = models.DateTimeField("Pagada en", null=True, blank=True)
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        db_table = "lib_fine"
        verbose_name = "Multa"
        verbose_name_plural = "Multas"
        ordering = ("-created_at", "-id")
        indexes = [
            models.Index(fields=["reader"], name="ix_libfine_reader"),
            models.Index(fields=["loan"], name="ix_libfine_loan"),
            models.Index(fields=["paid_at"], name="ix_libfine_paid_at"),
        ]

    def __str__(self) -> str:
            estado = "PAGADA" if self.paid_at else "PEND."
            return f"FINE#{self.id} {self.amount} · {self.reader_id} ({estado})"
    
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.amount is None or self.amount <= Decimal("0.00"):
            raise ValidationError("El monto de la multa debe ser positivo.")

    @transaction.atomic
    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)
        if is_new:
            FineTransaction.objects.create(
                reader=self.reader,
                loan=self.loan,
                amount=self.amount,
                direction="DEBIT",
                reason=f"Multa emitida #{self.pk}",
                recorded_by=None,
            )
            Reader.objects.filter(pk=self.reader_id).update(
                fines_balance=F("fines_balance") + self.amount
            )

    @transaction.atomic
    def mark_paid(self, *, actor=None, when=None, reason: str | None = None):
        """Marca la multa como pagada (pago total). Registra CREDIT y descuenta saldo."""
        if self.paid_at:
            return
        when = when or timezone.now()
        FineTransaction.objects.create(
            reader=self.reader,
            loan=self.loan,
            amount=self.amount,
            direction="CREDIT",
            reason=reason or f"Pago multa #{self.pk}",
            recorded_at=when,
            recorded_by=actor,
        )
        Reader.objects.filter(pk=self.reader_id).update(
            fines_balance=F("fines_balance") - self.amount
        )
        self.paid_at = when
        super().save(update_fields=["paid_at", "updated_at"])


class FineTransaction(TimeStampedModel):
    reader = models.ForeignKey(Reader, on_delete=models.CASCADE, related_name="fine_txs", verbose_name="Lector")
    loan = models.ForeignKey(Loan, on_delete=models.SET_NULL, null=True, blank=True, related_name="fine_txs", verbose_name="Préstamo")
    amount = models.DecimalField("Monto", max_digits=10, decimal_places=2)
    direction = models.CharField("Dirección", max_length=8, default="DEBIT")  # DEBIT|CREDIT
    reason = models.CharField("Motivo", max_length=140, blank=True, default="")
    recorded_at = models.DateTimeField("Registrada en", default=now_dt)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="library_fine_txs")

    objects = FineTxManager()

    class Meta:
        db_table = "lib_fine_tx"
        verbose_name = "Movimiento de multa"
        verbose_name_plural = "Movimientos de multas"
        ordering = ("-recorded_at", "-id")
        constraints = FINETX_CONSTRAINTS
        indexes = FINETX_INDEXES

    def __str__(self) -> str:
        sign = "-" if self.direction == "DEBIT" else "+"
        return f"FINE#{self.id} {sign}{self.amount} → {self.reader_id}"

    def clean(self):
        if self.direction not in FINETX_DIRS:
            from django.core.exceptions import ValidationError
            raise ValidationError("Dirección inválida para movimiento de multa.")
