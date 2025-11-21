from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from .constraints import (
    EVALUATION_CONSTRAINTS,
    EVALUATION_GRADE_CONSTRAINTS,
    EVALUATION_GRADE_INDEXES,
    EVALUATION_INDEXES,
    PERIOD_CLOSURE_CONSTRAINTS,
    PERIOD_CLOSURE_INDEXES,
)
from .managers import (
    EvaluationGradeManager,
    EvaluationManager,
    PeriodClosureManager,
)


# =========================================================
# Utilidades base
# =========================================================
def get_student_model_label() -> str:
    return getattr(settings, "ACADEMICO_STUDENT_MODEL", "academico.Student")


def eval_attachment_path(instance, filename: str) -> str:
    """
    Ruta para adjuntos de la evaluación:
    evaluaciones/<course_subject_id>/YYYY/MM/<filename>
    """
    dt = timezone.now()
    return f"evaluaciones/{instance.course_subject_id}/{dt:%Y}/{dt:%m}/{filename}"


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


# =========================================================
# Choices
# =========================================================
class EvaluationType(models.TextChoices):
    PRUEBA = "PRU", "Prueba"
    TAREA = "TAR", "Tarea"
    PROYECTO = "PRO", "Proyecto"
    EXPOSICION = "EXP", "Exposición"
    ACTITUDINAL = "ACT", "Actitudinal"
    OTRO = "OTR", "Otro"


class GradeStatus(models.TextChoices):
    VIGENTE = "VIG", "Vigente"
    EXIMIDO = "EXI", "Eximido"
    ANULADO = "ANU", "Anulado"


# =========================================================
# Modelos
# =========================================================
class Evaluation(TimeStampedModel):
    course_subject = models.ForeignKey(
        "academico.CourseSubject",
        on_delete=models.PROTECT,
        related_name="evaluations",
        verbose_name="Curso–Asignatura",
    )
    period = models.ForeignKey(
        "academico.AcademicPeriod",
        on_delete=models.PROTECT,
        related_name="evaluations",
        verbose_name="Periodo",
    )

    title = models.CharField("Título", max_length=120)
    type = models.CharField(
        "Tipo", max_length=3, choices=EvaluationType.choices, default=EvaluationType.PRUEBA
    )
    date = models.DateField("Fecha")
    weight = models.DecimalField(
        "Ponderación (%)",
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.0")), MaxValueValidator(Decimal("100.0"))],
    )

    is_published = models.BooleanField("Publicada", default=False)
    is_locked = models.BooleanField("Bloqueada", default=False)
    notes = models.TextField("Notas/Observaciones", blank=True, default="")
    attachment = models.FileField("Adjunto", upload_to=eval_attachment_path, null=True, blank=True)

    # cache de promedio de la evaluación
    avg_cache = models.DecimalField(
        "Promedio evaluación", max_digits=4, decimal_places=2, null=True, blank=True
    )

    objects = EvaluationManager()

    class Meta:
        verbose_name = "Evaluación"
        verbose_name_plural = "Evaluaciones"
        ordering = ["-date", "course_subject_id", "title"]
        db_table = "eval_evaluation"
        constraints = EVALUATION_CONSTRAINTS
        indexes = EVALUATION_INDEXES

    # -------------------------
    # Validaciones
    # -------------------------
    def clean(self):
        if self.period_id and self.course_subject_id:
            cs_period_id = self.course_subject.course.period_id
            if self.period_id != cs_period_id:
                raise ValidationError(
                    "El período de la evaluación debe coincidir con el del Curso–Asignatura."
                )

        if self.period_id and self.date:
            p = self.period
            if not (p.start_date <= self.date <= p.end_date):
                raise ValidationError(
                    "La fecha de la evaluación debe estar dentro del período académico."
                )
            
        if self.date and self.period_id and (self.date - self.period.start_date).days > 365:
            raise ValidationError(
                "La fecha de evaluación excede un año desde el inicio del período."
            )

        if self.course_subject_id and self.period_id:
            if PeriodClosure.objects.filter(
                course_subject=self.course_subject, period=self.period, is_closed=True
            ).exists():
                raise ValidationError(
                    "El período está cerrado para este Curso–Asignatura; "
                    "no se pueden crear/editar evaluaciones."
                )

        # Suma de ponderaciones ≤ 100%
        if self.course_subject_id and self.period_id and self.weight is not None:
            qs = Evaluation.objects.filter(course_subject=self.course_subject, period=self.period)
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            total = (qs.aggregate(s=models.Sum("weight"))["s"] or Decimal("0.0")) + self.weight
            if total > Decimal("100.0"):
                raise ValidationError(
                    f"La suma de ponderaciones excede el 100% (actual: {total}%)."
                )

    # -------------------------
    # Acciones de estado
    # -------------------------
    def publish(self):
        self.is_published = True
        self.save(update_fields=["is_published", "updated_at"])

    def unpublish(self):
        self.is_published = False
        self.save(update_fields=["is_published", "updated_at"])

    def lock(self):
        self.is_locked = True
        self.save(update_fields=["is_locked", "updated_at"])

    def unlock(self):
        if PeriodClosure.objects.filter(
            course_subject=self.course_subject, period=self.period, is_closed=True
        ).exists():
            raise PermissionDenied("El período está cerrado; no es posible desbloquear.")
        self.is_locked = False
        self.save(update_fields=["is_locked", "updated_at"])

    def recompute_average_cache(self):
        vals = EvaluationGrade.objects.filter(
            evaluation=self, status=GradeStatus.VIGENTE
        ).values_list("grade", flat=True)
        grades = list(vals)
        if grades:
            avg = sum(grades) / Decimal(len(grades))
            self.avg_cache = avg.quantize(Decimal("0.01"))
        else:
            self.avg_cache = None
        self.save(update_fields=["avg_cache", "updated_at"])

    def __str__(self):
        return f"{self.title} · {self.course_subject} · {self.date}"


class EvaluationGrade(TimeStampedModel):
    evaluation = models.ForeignKey(
        Evaluation, on_delete=models.CASCADE, related_name="grades", verbose_name="Evaluación"
    )
    student = models.ForeignKey(
        get_student_model_label(),
        on_delete=models.CASCADE,
        related_name="evaluation_grades",
        verbose_name="Estudiante",
    )
    grade = models.DecimalField(
        "Nota",
        max_digits=4,
        decimal_places=1,
        validators=[MinValueValidator(Decimal("1.0")), MaxValueValidator(Decimal("7.0"))],
    )
    status = models.CharField(
        "Estado", max_length=3, choices=GradeStatus.choices, default=GradeStatus.VIGENTE
    )
    comment = models.CharField("Observación", max_length=240, blank=True, default="")

    objects = EvaluationGradeManager()

    class Meta:
        verbose_name = "Nota de Evaluación"
        verbose_name_plural = "Notas de Evaluación"
        db_table = "eval_grade"
        ordering = ["student_id"]
        constraints = EVALUATION_GRADE_CONSTRAINTS
        indexes = EVALUATION_GRADE_INDEXES

    def clean(self):
        ev = self.evaluation
        if ev.is_locked:
            raise ValidationError("La evaluación está bloqueada; no se pueden modificar notas.")
        if PeriodClosure.objects.filter(
            course_subject=ev.course_subject, period=ev.period, is_closed=True
        ).exists():
            raise ValidationError("El período está cerrado; no se pueden modificar notas.")

    @property
    def course_average(self) -> Decimal | None:
        """
        Promedio acumulado del estudiante en el curso–asignatura.
        """
        qs = EvaluationGrade.objects.filter(
            student=self.student,
            evaluation__course_subject=self.evaluation.course_subject,
            evaluation__period=self.evaluation.period,
            status=GradeStatus.VIGENTE,
        ).values_list("grade", flat=True)
        grades = list(qs)
        return (sum(grades) / len(grades)) if grades else None

    def __str__(self):
        return (
            f"{self.student_id} · {self.evaluation_id} · {self.grade} ({self.get_status_display()})"
        )


class PeriodClosure(TimeStampedModel):
    course_subject = models.ForeignKey(
        "academico.CourseSubject",
        on_delete=models.PROTECT,
        related_name="period_closures",
        verbose_name="Curso–Asignatura",
    )
    period = models.ForeignKey(
        "academico.AcademicPeriod",
        on_delete=models.PROTECT,
        related_name="period_closures",
        verbose_name="Periodo",
    )
    is_closed = models.BooleanField("Cerrado", default=False)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="eval_period_closures",
        verbose_name="Cerrado por",
    )
    closed_at = models.DateTimeField("Cerrado en", null=True, blank=True)

    weights_sum_snapshot = models.DecimalField(
        "Suma de ponderaciones (%)", max_digits=6, decimal_places=2, null=True, blank=True
    )
    weights_exact_100 = models.BooleanField("Suma = 100%", default=False)

    notes = models.TextField("Notas de cierre", blank=True, default="")

    objects = PeriodClosureManager()

    class Meta:
        verbose_name = "Cierre de Periodo (Curso–Asignatura)"
        verbose_name_plural = "Cierres de Periodo (Curso–Asignatura)"
        db_table = "eval_period_closure"
        ordering = ["-created_at"]
        constraints = PERIOD_CLOSURE_CONSTRAINTS
        indexes = PERIOD_CLOSURE_INDEXES

    def clean(self):
        if self.course_subject_id and self.period_id:
            cs_period = self.course_subject.course.period_id
            if self.period_id != cs_period:
                raise ValidationError(
                    "El período del cierre debe coincidir con el del Curso–Asignatura."
                )

    def compute_weights_sum(self) -> Decimal:
        s = Evaluation.objects.filter(
            course_subject=self.course_subject, period=self.period
        ).aggregate(s=models.Sum("weight"))["s"] or Decimal("0.0")
        return s

    def close(self, by_user=None, notes: str = ""):
        if self.is_closed:
            return
        wsum = self.compute_weights_sum()
        if wsum > Decimal("100.0"):
            raise ValidationError(
                f"No se puede cerrar: la suma de ponderaciones excede 100% (actual {wsum}%)."
            )
        self.weights_sum_snapshot = wsum
        self.weights_exact_100 = wsum == Decimal("100.0")
        self.is_closed = True
        self.closed_by = by_user or self.closed_by
        self.closed_at = timezone.now()
        self.updated_at = timezone.now()
        self.notes = notes or self.notes
        self.full_clean()
        self.save(
            update_fields=[
                "is_closed",
                "closed_by",
                "closed_at",
                "weights_sum_snapshot",
                "weights_exact_100",
                "notes",
                "updated_at",
            ]
        )
        Evaluation.objects.filter(course_subject=self.course_subject, period=self.period).update(
            is_locked=True
        )

    def reopen(self, by_user=None, notes: str = ""):
        self.is_closed = False
        self.closed_by = by_user
        self.closed_at = None
        self.notes = notes or self.notes
        self.save(update_fields=["is_closed", "closed_by", "closed_at", "notes", "updated_at"])

    def __str__(self):
        estado = "Cerrado" if self.is_closed else "Abierto"
        return f"{self.course_subject} · {self.period} · {estado}"
