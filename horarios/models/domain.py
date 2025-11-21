from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .constraints import (
    ROOM_CONSTRAINTS, ROOM_INDEXES,
    BLOCK_CONSTRAINTS, BLOCK_INDEXES,
    TT_CONSTRAINTS, TT_INDEXES,
    EXC_CONSTRAINTS, EXC_INDEXES,
)

# ======================================================
# Utilidades base / helpers de labels cruzados
# ======================================================
def get_period_model_label() -> str:
    return getattr(settings, "ACADEMICO_PERIOD_MODEL", "academico.AcademicPeriod")

def get_course_subject_model_label() -> str:
    return getattr(settings, "ACADEMICO_COURSE_SUBJECT_MODEL", "academico.CourseSubject")

def now_dt():
    return timezone.now()

# ======================================================
# Enums “ligeros”
# ======================================================
VALID_DAYS = tuple(range(1, 7)) 
EXC_ACTIONS = ("CANCEL", "MOVE", "ROOM", "SUBSTITUTE")

# ======================================================
# Base con timestamps
# ======================================================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True

# ======================================================
# Sala/Aula
# ======================================================
class Room(TimeStampedModel):
    code = models.CharField("Código", max_length=32, unique=True)
    name = models.CharField("Nombre", max_length=120)
    capacity = models.PositiveIntegerField("Capacidad", default=0)
    features = models.JSONField("Características (JSON)", default=dict, blank=True)
    is_active = models.BooleanField("Activa", default=True)
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        db_table = "tt_room"
        verbose_name = "Sala"
        verbose_name_plural = "Salas"
        ordering = ("code",)
        constraints = ROOM_CONSTRAINTS
        indexes = ROOM_INDEXES

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"

# ======================================================
# Bloques horarios
# ======================================================
class BlockDefinition(TimeStampedModel):
    code = models.CharField("Código", max_length=16, unique=True)
    start_time = models.TimeField("Inicio")
    end_time = models.TimeField("Término")
    minutes = models.PositiveSmallIntegerField("Duración (min)", default=0, help_text="Se autocalcula si es 0.")
    is_active = models.BooleanField("Activo", default=True)
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        db_table = "tt_block"
        verbose_name = "Bloque horario"
        verbose_name_plural = "Bloques horarios"
        ordering = ("start_time", "code")
        constraints = BLOCK_CONSTRAINTS
        indexes = BLOCK_INDEXES

    def clean(self):
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            raise ValidationError("start_time debe ser menor que end_time.")

    def save(self, *args, **kwargs):
        if self.start_time and self.end_time and (not self.minutes or self.minutes == 0):
            dt0 = timezone.datetime.combine(timezone.now().date(), self.start_time)
            dt1 = timezone.datetime.combine(timezone.now().date(), self.end_time)
            if timezone.is_naive(dt0):
                dt0 = timezone.make_aware(dt0)
            if timezone.is_naive(dt1):
                dt1 = timezone.make_aware(dt1)
            self.minutes = max(0, int((dt1 - dt0).total_seconds() / 60.0))
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.code} {self.start_time:%H:%M}-{self.end_time:%H:%M}"

# ======================================================
# Horario por Curso–Asignatura
# ======================================================
class TimetableEntry(TimeStampedModel):
    period = models.ForeignKey(
        get_period_model_label(), on_delete=models.PROTECT,
        related_name="timetable_entries", verbose_name="Período"
    )
    course_subject = models.ForeignKey(
        get_course_subject_model_label(), on_delete=models.PROTECT,
        related_name="timetable_entries", verbose_name="Curso–Asignatura"
    )

    day_of_week = models.PositiveSmallIntegerField("Día (1=lunes…7=domingo)")
    block = models.ForeignKey(
        BlockDefinition, on_delete=models.PROTECT,
        related_name="timetable_entries", verbose_name="Bloque"
    )

    room = models.ForeignKey(
        Room, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="timetable_entries", verbose_name="Sala"
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="timetable_entries", verbose_name="Docente"
    )

    is_active = models.BooleanField("Activo", default=True)
    color = models.CharField("Color (hex)", max_length=7, blank=True, default="")
    notes = models.CharField("Notas", max_length=240, blank=True, default="")

    class Meta:
        db_table = "tt_entry"
        verbose_name = "Bloque de horario"
        verbose_name_plural = "Bloques de horario"
        ordering = ("period", "course_subject_id", "day_of_week", "block__start_time")
        constraints = TT_CONSTRAINTS
        indexes = TT_INDEXES

    def clean(self):
        if self.day_of_week not in VALID_DAYS:
            raise ValidationError("day_of_week debe estar entre 1(lunes) y 7(domingo).")

        try:
            cs_period_id = getattr(self.course_subject.course, "period_id", None)
            if cs_period_id and self.period_id and cs_period_id != self.period_id:
                raise ValidationError("El período no coincide con el del Curso–Asignatura.")
        except Exception:
            pass

    def __str__(self) -> str:
        subj = getattr(self.course_subject, "subject", None)
        subj_code = getattr(subj, "code", None) or getattr(subj, "name", "Asignatura")
        return f"{self.period_id} · CS#{self.course_subject_id}({subj_code}) · d{self.day_of_week} {self.block.code}"

    def as_datetime_range(self, on_date) -> tuple[timezone.datetime, timezone.datetime]:
        start_dt = timezone.make_aware(timezone.datetime.combine(on_date, self.block.start_time))
        end_dt = timezone.make_aware(timezone.datetime.combine(on_date, self.block.end_time))
        return (start_dt, end_dt)

# ======================================================
# Excepciones puntuales de horario (anulación/cambio)
# ======================================================
class TimetableException(TimeStampedModel):
    timetable = models.ForeignKey(
        TimetableEntry, on_delete=models.CASCADE,
        related_name="exceptions", verbose_name="Entrada de horario"
    )
    date = models.DateField("Fecha de la excepción")
    action = models.CharField("Acción", max_length=16, help_text="CANCEL|MOVE|ROOM|SUBSTITUTE")
    reason = models.CharField("Motivo", max_length=240, blank=True, default="")

    # Datos de la excepción
    new_block = models.ForeignKey(
        BlockDefinition, on_delete=models.PROTECT,
        null=True, blank=True, related_name="exception_new_block", verbose_name="Nuevo bloque"
    )
    new_room = models.ForeignKey(
        Room, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="exception_new_room", verbose_name="Nueva sala"
    )
    new_teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="exception_new_teacher", verbose_name="Docente sustituto"
    )

    class Meta:
        db_table = "tt_exception"
        verbose_name = "Excepción de horario"
        verbose_name_plural = "Excepciones de horario"
        ordering = ("-date", "-id")
        constraints = EXC_CONSTRAINTS
        indexes = EXC_INDEXES
        unique_together = (("timetable", "date", "action"),)

    def clean(self):
        if self.action not in EXC_ACTIONS:
            raise ValidationError("Acción de excepción inválida.")

        if self.action == "CANCEL":
            pass
        elif self.action == "MOVE":
            if not self.new_block_id:
                raise ValidationError("Para MOVE debe indicar new_block.")
        elif self.action == "ROOM":
            if not self.new_room_id:
                raise ValidationError("Para ROOM debe indicar new_room.")
        elif self.action == "SUBSTITUTE":
            if not self.new_teacher_id:
                raise ValidationError("Para SUBSTITUTE debe indicar new_teacher.")

    def __str__(self) -> str:
        return f"EXC {self.date} {self.action} · TT#{self.timetable_id}"
