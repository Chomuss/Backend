from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from ..models.managers import EnrollmentManager, MovementManager
from ..models.constraints import ENROLLMENT_CONSTRAINTS, ENROLLMENT_INDEXES, MOVEMENT_INDEXES


# ======================================================
# Base
# ======================================================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


# ======================================================
# Catálogo de causales de retiro/término
# ======================================================
class WithdrawalReason(TimeStampedModel):
    code = models.CharField("Código", max_length=20, unique=True)
    name = models.CharField("Nombre", max_length=120, unique=True)
    active = models.BooleanField("Activa", default=True)

    class Meta:
        db_table = "mat_withdrawal_reason"
        verbose_name = "Causal de retiro"
        verbose_name_plural = "Causales de retiro"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


# ======================================================
# Matrícula
# ======================================================
class Enrollment(TimeStampedModel):
    """
    Matrícula del estudiante en un curso (por período).
    Regla clave: sólo UNA matrícula activa por estudiante (constraint condicional).
    """

    student = models.ForeignKey(
        "academico.Student",
        on_delete=models.CASCADE,
        related_name="enrollments",
        verbose_name="Estudiante",
    )
    course = models.ForeignKey(
        "academico.Course",
        on_delete=models.PROTECT,
        related_name="enrollments",
        verbose_name="Curso",
    )

    start_date = models.DateField("Inicio", default=timezone.localdate)
    end_date = models.DateField("Fin", null=True, blank=True)

    # Estado ligero
    is_active = models.BooleanField("Activa", default=True)

    # Motivo opcional al terminar
    withdrawal_reason = models.ForeignKey(
        WithdrawalReason,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Causal de retiro",
    )
    notes = models.CharField("Notas", max_length=255, blank=True, default="")

    objects = EnrollmentManager()

    class Meta:
        db_table = "mat_enrollment"
        verbose_name = "Matrícula"
        verbose_name_plural = "Matrículas"
        ordering = ["-start_date", "-id"]
        constraints = ENROLLMENT_CONSTRAINTS
        indexes = ENROLLMENT_INDEXES

    # ---- Validaciones de dominio ----
    def clean(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValidationError("La fecha de fin no puede ser anterior a la fecha de inicio.")

    # ---- Propiedades de ayuda ----
    @property
    def status(self) -> str:
        if self.is_active:
            return "Activa"
        return "Terminada" if self.end_date else "Inactiva"

    @property
    def period(self):
        """Periodo académico derivado del curso."""
        return getattr(self.course, "period", None)

    def __str__(self) -> str:
        base = getattr(self.student, "full_name", None) or f"#{self.student_id}"
        return f"{base} → {self.course} ({self.status})"


# ======================================================
# Bitácora de movimientos de matrícula
# ======================================================
class MovementType(models.TextChoices):
    ENROLL = "ENROLL", "Inscripción"
    END = "END", "Término"
    TRANSFER_OUT = "TRANSFER_OUT", "Traslado (salida)"
    TRANSFER_IN = "TRANSFER_IN", "Traslado (entrada)"


class EnrollmentMovement(TimeStampedModel):
    """
    Historial de movimientos asociados a una matrícula.
    Útil para auditoría, KPIs y recuperación de estados.
    """

    enrollment = models.ForeignKey(
        Enrollment,
        on_delete=models.CASCADE,
        related_name="movements",
        verbose_name="Matrícula",
    )
    movement_type = models.CharField(
        "Tipo de movimiento", max_length=20, choices=MovementType.choices
    )
    happened_at = models.DateTimeField("Ocurrido en", default=timezone.now)

    # Traslados: opcional desde/hacia curso
    from_course = models.ForeignKey(
        "academico.Course",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movement_from",
        verbose_name="Desde curso",
    )
    to_course = models.ForeignKey(
        "academico.Course",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movement_to",
        verbose_name="Hacia curso",
    )

    # Actor (quien ejecuta la acción)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="enrollment_movements",
        verbose_name="Ejecutado por",
    )

    notes = models.CharField("Notas", max_length=255, blank=True, default="")

    objects = MovementManager()

    class Meta:
        db_table = "mat_enrollment_movement"
        verbose_name = "Movimiento de matrícula"
        verbose_name_plural = "Movimientos de matrícula"
        ordering = ["-happened_at", "-id"]
        indexes = MOVEMENT_INDEXES

    def clean(self):
        if self.movement_type in {MovementType.TRANSFER_OUT, MovementType.TRANSFER_IN}:
            if not (self.from_course or self.to_course):
                raise ValidationError(
                    "Para movimientos de traslado, debe especificar 'from_course' o 'to_course'."
                )

    def __str__(self) -> str:
        return f"{self.get_movement_type_display()} @ {self.happened_at:%Y-%m-%d %H:%M}"
