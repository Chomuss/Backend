from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

from .managers import (
    AcademicPeriodManager,
    CourseManager,
    CourseSubjectManager,
    StudentManager,
    SubjectManager,
    TeacherAssignmentManager,
)
from .constraints import (
    PERIOD_CONSTRAINTS, PERIOD_INDEXES,
    COURSE_CONSTRAINTS, COURSE_INDEXES,
    SUBJECT_CONSTRAINTS, SUBJECT_INDEXES,
    COURSE_SUBJECT_CONSTRAINTS, COURSE_SUBJECT_INDEXES,
    TEACHER_ASSIGN_CONSTRAINTS, TEACHER_ASSIGN_INDEXES,
    STUDENT_CONSTRAINTS, STUDENT_INDEXES,
)

# ==============================
# Base
# ==============================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


# ==============================
# Catálogos académicos
# ==============================
class AcademicPeriod(TimeStampedModel):
    name = models.CharField("Nombre", max_length=50, unique=True, help_text='Ej.: "2025" o "2025 S1"')
    start_date = models.DateField("Fecha inicio")
    end_date = models.DateField("Fecha fin")
    is_active = models.BooleanField("Activo", default=False)

    objects = AcademicPeriodManager()

    class Meta:
        verbose_name = "Periodo Académico"
        verbose_name_plural = "Periodos Académicos"
        ordering = ["-start_date", "name"]
        db_table = "acad_period"
        constraints = PERIOD_CONSTRAINTS
        indexes = PERIOD_INDEXES

    def clean(self):
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError("La fecha fin no puede ser anterior a la fecha inicio.")
        if self.is_active:
            qs = AcademicPeriod.objects.active()
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            if qs.exists():
                raise ValidationError("Ya existe otro período activo.")

    def __str__(self):
        return self.name


class Grade(models.IntegerChoices):
    PRE_K = 0, "Pre-Kínder"
    K = 1, "Kínder"
    G1 = 2, "1° Básico"
    G2 = 3, "2° Básico"
    G3 = 4, "3° Básico"
    G4 = 5, "4° Básico"
    G5 = 6, "5° Básico"
    G6 = 7, "6° Básico"
    G7 = 8, "7° Básico"
    G8 = 9, "8° Básico"
    G9 = 10, "1° Medio"
    G10 = 11, "2° Medio"
    G11 = 12, "3° Medio"
    G12 = 13, "4° Medio"


class Course(TimeStampedModel):
    period = models.ForeignKey(AcademicPeriod, on_delete=models.PROTECT, related_name="courses", verbose_name="Periodo")
    grade = models.PositiveSmallIntegerField(
        "Nivel", choices=Grade.choices, validators=[MinValueValidator(0), MaxValueValidator(13)]
    )
    section = models.CharField(
        "Sección", max_length=2,
        validators=[RegexValidator(r"^[A-Za-z0-9]{1,2}$", "Use 1–2 caracteres alfanuméricos.")]
    )
    alias = models.CharField("Alias visible", max_length=20, blank=True, help_text='Opcional: ej. "1°B Tarde".')
    capacity = models.PositiveSmallIntegerField(
        "Cupos", default=45, validators=[MinValueValidator(1), MaxValueValidator(60)]
    )
    homeroom_teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="homeroom_courses", verbose_name="Profesor Jefe"
    )
    is_active = models.BooleanField("Activo", default=True)

    objects = CourseManager()

    class Meta:
        verbose_name = "Curso"
        verbose_name_plural = "Cursos"
        ordering = ["period__start_date", "grade", "section"]
        db_table = "acad_course"
        constraints = COURSE_CONSTRAINTS
        indexes = COURSE_INDEXES

    def save(self, *args, **kwargs):
        if self.section:
            self.section = self.section.upper()
        super().save(*args, **kwargs)

    @property
    def label(self) -> str:
        base = self.get_grade_display()
        return self.alias or f"{base} {self.section}"

    def __str__(self):
        return f"{self.label} · {self.period}"


class SubjectArea(models.TextChoices):
    LENGUAJE = "LEN", "Lenguaje y Comunicación"
    MATEMATICAS = "MAT", "Matemáticas"
    CIENCIAS = "CIE", "Ciencias Naturales"
    HISTORIA = "HIS", "Historia y Cs. Sociales"
    INGLES = "ING", "Inglés"
    ARTES = "ART", "Artes"
    EDUC_FISICA = "EFI", "Educación Física"
    TECNOLOGIA = "TEC", "Tecnología"
    ORIENTACION = "ORI", "Orientación"
    OTRO = "OTR", "Otro"


class Subject(TimeStampedModel):
    code = models.CharField("Código", max_length=12, unique=True, help_text="Ej.: MAT1, LEN3.")
    name = models.CharField("Nombre", max_length=100, unique=True)
    short_name = models.CharField("Nombre corto", max_length=30, unique=True)
    area = models.CharField("Área", max_length=3, choices=SubjectArea.choices, default=SubjectArea.OTRO)
    is_elective = models.BooleanField("Es optativa", default=False)
    active = models.BooleanField("Activa", default=True)

    objects = SubjectManager()

    class Meta:
        verbose_name = "Asignatura"
        verbose_name_plural = "Asignaturas"
        ordering = ["name"]
        db_table = "acad_subject"
        constraints = SUBJECT_CONSTRAINTS
        indexes = SUBJECT_INDEXES

    def __str__(self):
        return f"{self.name} ({self.code})"


class CourseSubject(TimeStampedModel):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="course_subjects", verbose_name="Curso")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="course_subjects", verbose_name="Asignatura")
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="teaching_subjects", verbose_name="Docente responsable"
    )
    students = models.ManyToManyField(
        "academico.Student", related_name="courses", verbose_name="Estudiantes del curso", blank=True
    )
    weekly_hours = models.PositiveSmallIntegerField(
        "Horas semanales", default=2, validators=[MinValueValidator(1), MaxValueValidator(20)]
    )
    is_elective = models.BooleanField("Optativa en este curso", default=False)
    active = models.BooleanField("Activo", default=True)

    objects = CourseSubjectManager()

    class Meta:
        verbose_name = "Asignatura por Curso"
        verbose_name_plural = "Asignaturas por Curso"
        ordering = ["course__period__start_date", "course__grade", "course__section", "subject__name"]
        db_table = "acad_course_subject"
        constraints = COURSE_SUBJECT_CONSTRAINTS
        indexes = COURSE_SUBJECT_INDEXES

    def __str__(self):
        teacher_name = f" · {self.teacher.get_full_name()}" if self.teacher else ""
        return f"{self.course} · {self.subject.short_name}{teacher_name}"


class TeacherRole(models.TextChoices):
    TITULAR = "TIT", "Titular"
    SUPLENTE = "SUP", "Suplente"
    COTEACH = "CO", "Co-docente"


class TeacherAssignment(TimeStampedModel):
    course_subject = models.ForeignKey(
        CourseSubject, on_delete=models.CASCADE, related_name="teacher_assignments", verbose_name="Curso–Asignatura"
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="teaching_assignments", verbose_name="Docente"
    )
    role = models.CharField("Rol", max_length=3, choices=TeacherRole.choices, default=TeacherRole.TITULAR)
    start_date = models.DateField("Inicio", default=timezone.now)
    end_date = models.DateField("Fin", null=True, blank=True)

    objects = TeacherAssignmentManager()

    class Meta:
        verbose_name = "Asignación de Docente"
        verbose_name_plural = "Asignaciones de Docentes"
        ordering = ["-start_date"]
        db_table = "acad_teacher_assignment"
        constraints = TEACHER_ASSIGN_CONSTRAINTS
        indexes = TEACHER_ASSIGN_INDEXES

    @property
    def is_active(self) -> bool:
        today = timezone.localdate()
        return (self.start_date <= today) and (self.end_date is None or self.end_date >= today)

    def clean(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValidationError("La fecha de fin no puede ser anterior al inicio.")

    def __str__(self):
        return f"{self.teacher} → {self.course_subject} ({self.get_role_display()})"


class AcademicEventType(models.TextChoices):
    FERIADO = "FER", "Feriado"
    REUNION = "REU", "Reunión"
    PRUEBA_GLOBAL = "PRU", "Evaluación Institucional"
    OTRO = "OTR", "Otro"


class AcademicCalendarEvent(TimeStampedModel):
    period = models.ForeignKey(AcademicPeriod, on_delete=models.CASCADE, related_name="calendar_events", verbose_name="Periodo")
    title = models.CharField("Título", max_length=120)
    event_type = models.CharField("Tipo", max_length=3, choices=AcademicEventType.choices, default=AcademicEventType.OTRO)
    start = models.DateTimeField("Inicio")
    end = models.DateTimeField("Fin")
    location = models.CharField("Lugar", max_length=120, blank=True, default="")
    notes = models.TextField("Notas", blank=True, default="")

    class Meta:
        verbose_name = "Evento Académico"
        verbose_name_plural = "Eventos Académicos"
        ordering = ["start"]
        db_table = "acad_calendar_event"
        constraints = [
            models.CheckConstraint(check=models.Q(end__gte=models.F("start")), name="ck_event_datetime_valid")
        ]
        indexes = [
            models.Index(fields=["period", "start", "event_type"], name="ix_event_period_start_type")
        ]

    def clean(self):
        if self.end < self.start:
            raise ValidationError("La fecha/hora de fin no puede ser anterior al inicio.")

    def __str__(self):
        return f"{self.title} — {self.period}"


# ==============================
# Estudiantes (sin Enrollment aquí)
# ==============================
class Gender(models.TextChoices):
    MASCULINO = "M", "Masculino"
    FEMENINO = "F", "Femenino"
    OTRO = "O", "Otro/Prefiere no decir"


class AcademicRisk(models.TextChoices):
    BAJO = "BAJO", "Bajo"
    MEDIO = "MEDIO", "Medio"
    ALTO = "ALTO", "Alto"


class Student(TimeStampedModel):
    rut = models.CharField("RUT", max_length=12, unique=True, null=True, blank=True, help_text="Formato libre, validación externa opcional.")
    first_name = models.CharField("Nombres", max_length=100)
    last_name = models.CharField("Apellidos", max_length=100)
    middle_name = models.CharField("Segundo nombre", max_length=100, blank=True, default="")
    birth_date = models.DateField("Fecha de nacimiento", null=True, blank=True)
    gender = models.CharField("Género", max_length=1, choices=Gender.choices, blank=True, default="")
    email = models.EmailField("Email", blank=True, default="")
    phone = models.CharField("Teléfono", max_length=20, blank=True, default="")
    address = models.CharField("Dirección", max_length=200, blank=True, default="")
    guardians = models.ManyToManyField(
        settings.AUTH_USER_MODEL, related_name="students_guarded", blank=True, verbose_name="Apoderados/Guardianes"
    )
    is_active = models.BooleanField("Activo", default=True)
    risk_level = models.CharField(
        "Nivel de riesgo académico", max_length=10, choices=AcademicRisk.choices, default=AcademicRisk.BAJO,
        help_text="Se actualiza automáticamente según el porcentaje de ausencias injustificadas."
    )

    objects = StudentManager()

    class Meta:
        verbose_name = "Estudiante"
        verbose_name_plural = "Estudiantes"
        db_table = "acad_student"
        ordering = ["last_name", "first_name", "id"]
        constraints = STUDENT_CONSTRAINTS
        indexes = STUDENT_INDEXES

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join([p for p in parts if p]).strip()

    def __str__(self) -> str:
        base = self.full_name or f"#{self.pk}"
        return f"{base} ({self.rut})" if self.rut else base

    @property
    def current_enrollment(self):
        """
        Sigue disponible: usa el related_name desde `matriculas.Enrollment`.
        """
        return self.enrollments.filter(is_active=True).order_by("-start_date", "-id").first()

    @property
    def current_course(self):
        e = self.current_enrollment
        return e.course if e else None
