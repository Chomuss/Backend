from __future__ import annotations

import mimetypes
from typing import Iterable, Optional

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models, transaction
from django.utils import timezone


from .managers import ObservationManager, FollowUpManager, ActionManager

# ======================================================
# Valores 
# ======================================================
OBSERVATION_TYPES = ("ACADEMICA", "CONVIVENCIA", "ASISTENCIA", "SALUD", "SOCIAL", "OTRO")
OBSERVATION_STATUSES = ("ABIERTA", "EN_GESTION", "DERIVADA", "CERRADA")
SEVERITY_LEVELS = ("BAJA", "MEDIA", "ALTA", "CRITICA")
VISIBILITY_SCOPES = ("EQUIPO_CURSO", "INTERNAL")
CONSENT_STATUSES = ("NO_APLICA", "PENDIENTE", "CONCEDIDO", "REVOCADO")

FOLLOWUP_STATUSES = ("PENDIENTE", "CUMPLIDO", "CANCELADO")
ACTION_TYPES = ("LLAMADO", "REUNION", "COMPROMISO", "DERIVACION", "OTRA")
COMPLIANCE_VALUES = ("NO_APLICA", "TOTAL", "PARCIAL", "INCUMPLIDO")

REFERRAL_TYPES = ("ORIENTACION", "CONVIVENCIA", "PSICOLOGIA", "ASISTENCIA_SOCIAL", "EXTERNA")


# ======================================================
# Utilidades base
# ======================================================
def now_dt():
    return timezone.now()


def get_student_model_label() -> str:
    return getattr(settings, "ACADEMICO_STUDENT_MODEL", "academico.Student")


def get_course_model_label() -> str:
    return getattr(settings, "ACADEMICO_COURSE_MODEL", "academico.Course")


def get_period_model_label() -> str:
    return getattr(settings, "ACADEMICO_PERIOD_MODEL", "academico.AcademicPeriod")


from typing import TYPE_CHECKING, Type, cast

if TYPE_CHECKING:
    from ..models.domain import User as UserModel

User: "Type[UserModel]" = cast("Type[UserModel]", get_user_model())



class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


# ======================================================
# Catálogo de etiquetas
# ======================================================
class ObservationTag(TimeStampedModel):
    name = models.CharField("Nombre", max_length=64, unique=True)
    slug = models.SlugField("Slug", max_length=72, unique=True)
    active = models.BooleanField("Activa", default=True)

    class Meta:
        db_table = "obs_tag"
        verbose_name = "Etiqueta de observación"
        verbose_name_plural = "Etiquetas de observación"
        ordering = ("name",)
        indexes = [models.Index(fields=["active"], name="ix_obstag_active")]

    def __str__(self) -> str:
        return self.name


# ======================================================
# Observación principal
# ======================================================
class Observation(TimeStampedModel):
    student = models.ForeignKey(
        get_student_model_label(),
        on_delete=models.CASCADE,
        related_name="observations",
        verbose_name="Estudiante",
    )
    period = models.ForeignKey(
        get_period_model_label(),
        on_delete=models.PROTECT,
        related_name="observations",
        verbose_name="Período",
        null=True,
        blank=True,
    )
    course = models.ForeignKey(
        get_course_model_label(),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="observations",
        verbose_name="Curso",
    )

    author = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="observations_authored"
    )
    coauthor = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="observations_coauthored"
    )
    assigned_to = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="observations_assigned"
    )
    watchers = models.ManyToManyField(
        User, blank=True, related_name="observations_watching", verbose_name="Observadores"
    )

    type = models.CharField("Tipo", max_length=16, default="ACADEMICA")
    status = models.CharField("Estado", max_length=16, default="ABIERTA")
    severity = models.CharField("Severidad", max_length=16, default="BAJA")

    title = models.CharField("Título", max_length=140, help_text="Resumen breve de la observación.")
    summary = models.TextField("Descripción", help_text="Describe hechos de forma objetiva y respetuosa.")
    occurred_at = models.DateTimeField("Ocurrió en", default=now_dt)

    sensitive = models.BooleanField("Contiene datos sensibles", default=False)
    visibility_scope = models.CharField("Visibilidad", max_length=24, default="EQUIPO_CURSO")

    consent_status = models.CharField("Consentimiento apoderados", max_length=16, default="NO_APLICA")
    consent_record = models.TextField(
        "Registro de consentimiento", blank=True, default="", help_text="Cómo/cuándo se obtuvo el consentimiento (si aplica)."
    )

    details = models.JSONField("Detalles estructurados", blank=True, default=dict)
    tags = models.ManyToManyField(ObservationTag, blank=True, related_name="observations")

    shared_with_guardians = models.BooleanField("Compartida con apoderados", default=False)
    last_shared_at = models.DateTimeField("Última compartición", null=True, blank=True)

    referred_to = models.CharField("Derivación breve (texto)", max_length=120, blank=True, default="")

    # --- Manager personalizado ---
    objects = ObservationManager()

    class Meta:
        db_table = "obs_observation"
        verbose_name = "Observación"
        verbose_name_plural = "Observaciones"
        ordering = ("-occurred_at", "-id")
        constraints = [
            models.CheckConstraint(name="ck_obs_type_valid",
                                   check=models.Q(type__in=OBSERVATION_TYPES)),
            models.CheckConstraint(name="ck_obs_status_valid",
                                   check=models.Q(status__in=OBSERVATION_STATUSES)),
            models.CheckConstraint(name="ck_obs_severity_valid",
                                   check=models.Q(severity__in=SEVERITY_LEVELS)),
            models.CheckConstraint(name="ck_obs_visibility_valid",
                                   check=models.Q(visibility_scope__in=VISIBILITY_SCOPES)),
            models.CheckConstraint(name="ck_obs_consent_valid",
                                   check=models.Q(consent_status__in=CONSENT_STATUSES)),
            models.CheckConstraint(
                name="ck_obs_consent_if_sensitive",
                check=models.Q(sensitive=False)
                      | models.Q(shared_with_guardians=False)
                      | models.Q(consent_status="CONCEDIDO"),
            ),
            models.CheckConstraint(
                name="ck_obs_title_not_blank",
                check=~models.Q(title=""),
            ),
            models.CheckConstraint(
                name="ck_obs_summary_not_blank",
                check=~models.Q(summary=""),
            ),
        ]
        indexes = [
            models.Index(fields=["student", "-occurred_at"], name="ix_obs_student_time"),
            models.Index(fields=["status", "severity"], name="ix_obs_status_sev"),
            models.Index(fields=["sensitive", "visibility_scope"], name="ix_obs_sensitive_scope"),
            models.Index(fields=["created_at"], name="ix_obs_created"),
            models.Index(fields=["period"], name="ix_obs_period"),
            models.Index(fields=["assigned_to"], name="ix_obs_assigned"),
        ]

    def __str__(self) -> str:
        return f"OBS#{self.id} {self.type} - {self.title}"

    # ---------------------------
    # Validaciones / Reglas
    # ---------------------------
    def clean(self):
        if self.type not in OBSERVATION_TYPES:
            raise ValidationError("Tipo de observación inválido.")
        if self.status not in OBSERVATION_STATUSES:
            raise ValidationError("Estado de observación inválido.")
        if self.severity not in SEVERITY_LEVELS:
            raise ValidationError("Severidad inválida.")
        if self.visibility_scope not in VISIBILITY_SCOPES:
            raise ValidationError("Visibilidad inválida.")
        if self.consent_status not in CONSENT_STATUSES:
            raise ValidationError("Estado de consentimiento inválido.")

        if self.sensitive and self.shared_with_guardians and self.consent_status != "CONCEDIDO":
            raise ValidationError("No se puede compartir info sensible sin consentimiento concedido.")

        if self.shared_with_guardians and self.consent_status == "NO_APLICA":
            raise ValidationError("Debe registrar consentimiento (pendiente/concedido/revocado) antes de compartir.")

        if not self.title.strip() or not self.summary.strip():
            raise ValidationError("Título y descripción son obligatorios.")

        if self.course_id and self.period_id:
            try:
                course_period_id = getattr(self.course, "period_id", None)
                if course_period_id and course_period_id != self.period_id:
                    raise ValidationError("El período no coincide con el del curso asignado.")
            except Exception:
                pass

    # ---------------------------
    # Helpers de dominio
    # ---------------------------
    @property
    def is_open(self) -> bool:
        return self.status != "CERRADA"

    @property
    def has_pending_followups(self) -> bool:
        return self.followups.filter(status="PENDIENTE").exists()

    def next_due_at(self) -> Optional[timezone.datetime]:
        return (
            self.followups.filter(status="PENDIENTE", due_at__isnull=False)
            .order_by("due_at")
            .values_list("due_at", flat=True)
            .first()
        )

    def reassign(self, to_user: Optional[User]) -> None:
        self.assigned_to = to_user
        self.save(update_fields=["assigned_to", "updated_at"])

    def add_watcher(self, user: User) -> None:
        if user:
            self.watchers.add(user)

    def remove_watcher(self, user: User) -> None:
        if user:
            self.watchers.remove(user)

    def add_tags(self, tags: Iterable["ObservationTag"] | None = None, *, by_slug: Iterable[str] = ()):
        if tags:
            self.tags.add(*tags)
        if by_slug:
            slugs = list(by_slug)
            existing = set(self.tags.filter(slug__in=slugs).values_list("slug", flat=True))
            missing = [s for s in slugs if s not in existing]
            if missing:
                to_add = list(ObservationTag.objects.filter(slug__in=missing))
                if to_add:
                    self.tags.add(*to_add)

    def escalate_severity(self, to: str):
        if to not in SEVERITY_LEVELS:
            raise ValidationError("Severidad inválida.")
        self.severity = to
        self.save(update_fields=["severity", "updated_at"])

    def set_visibility(self, scope: str):
        if scope not in VISIBILITY_SCOPES:
            raise ValidationError("Visibilidad inválida.")
        self.visibility_scope = scope
        self.save(update_fields=["visibility_scope", "updated_at"])

    @transaction.atomic
    def share_to_guardians(self, actor: User, reason: str = "", notes: str = ""):
        if self.sensitive and self.consent_status != "CONCEDIDO":
            raise PermissionDenied("No se puede compartir sin consentimiento concedido.")
        self.shared_with_guardians = True
        self.last_shared_at = now_dt()
        self.save(update_fields=["shared_with_guardians", "last_shared_at", "updated_at"])

    def close(self, *, force: bool = False):
        if not force and self.has_pending_followups:
            raise ValidationError("Hay seguimientos pendientes. Finalícelos o use force=True.")
        self.status = "CERRADA"
        self.save(update_fields=["status", "updated_at"])

    def reopen(self, *, to_status: str = "EN_GESTION"):
        if to_status not in OBSERVATION_STATUSES:
            raise ValidationError("Estado inválido de reapertura.")
        self.status = to_status
        self.save(update_fields=["status", "updated_at"])


# ======================================================
# Adjuntos (archivos)
# ======================================================
def observation_upload_to(instance: "ObservationAttachment", filename: str) -> str:
    ts = timezone.localtime()
    return f"observaciones/{instance.observation_id}/{ts:%Y/%m}/{filename}"


class ObservationAttachment(TimeStampedModel):
    observation = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="attachments")
    title = models.CharField("Título", max_length=140, blank=True, default="")
    file = models.FileField("Archivo", upload_to=observation_upload_to)
    content_type = models.CharField("MIME", max_length=80, blank=True, default="")
    size = models.PositiveIntegerField("Tamaño (bytes)", default=0)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="observation_uploads")

    class Meta:
        db_table = "obs_attachment"
        verbose_name = "Adjunto de observación"
        verbose_name_plural = "Adjuntos de observación"
        constraints = [models.CheckConstraint(name="ck_obsatt_size_nonneg", check=models.Q(size__gte=0))]
        indexes = [
            models.Index(fields=["observation"], name="ix_obsatt_obs"),
            models.Index(fields=["created_at"], name="ix_obsatt_created"),
        ]

    def __str__(self) -> str:
        return f"ATT#{self.id} obs={self.observation_id} {self.title or self.file.name}"

    def save(self, *args, **kwargs):
        try:
            if self.file and hasattr(self.file, "size"):
                self.size = int(self.file.size or 0)
            if self.file:
                guessed, _ = mimetypes.guess_type(self.file.name)
                if guessed:
                    self.content_type = guessed
            if not self.title:
                self.title = self.file.name.split("/")[-1]
        except Exception:
            pass
        super().save(*args, **kwargs)


# ======================================================
# Seguimientos (tareas)
# ======================================================
class FollowUp(TimeStampedModel):
    observation = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="followups")
    title = models.CharField("Título", max_length=140)
    notes = models.TextField("Notas", blank=True, default="")
    due_at = models.DateTimeField("Fecha objetivo", null=True, blank=True)

    status = models.CharField("Estado", max_length=16, default="PENDIENTE")
    responsible = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="observation_followups")
    completed_at = models.DateTimeField("Completado en", null=True, blank=True)

    # --- Manager ---
    objects = FollowUpManager()

    class Meta:
        db_table = "obs_followup"
        verbose_name = "Seguimiento"
        verbose_name_plural = "Seguimientos"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(name="ck_obsfup_status_valid",
                                   check=models.Q(status__in=FOLLOWUP_STATUSES)),
            models.CheckConstraint(
                name="ck_obsfup_completed_match_status",
                check=models.Q(status="CUMPLIDO", completed_at__isnull=False)
                      | (~models.Q(status="CUMPLIDO") & models.Q(completed_at__isnull=True)),
            ),
            models.CheckConstraint(
                name="ck_obsfup_due_ge_created",
                check=models.Q(due_at__isnull=True) | models.Q(due_at__gte=models.F("created_at")),
            ),
        ]
        indexes = [
            models.Index(fields=["observation", "status"], name="ix_obsfup_obs_status"),
            models.Index(fields=["due_at"], name="ix_obsfup_due"),
        ]

    def __str__(self) -> str:
        return f"FUP#{self.id} obs={self.observation_id} {self.title}"

    def clean(self):
        if self.status not in FOLLOWUP_STATUSES:
            raise ValidationError("Estado de seguimiento inválido.")
        if self.status == "CUMPLIDO" and not self.completed_at:
            raise ValidationError("Seguimiento cumplido requiere 'completed_at'.")
        if self.status != "CUMPLIDO" and self.completed_at:
            raise ValidationError("'completed_at' debe ser nulo salvo estado CUMPLIDO.")

    def mark_done(self):
        self.status = "CUMPLIDO"
        self.completed_at = now_dt()
        self.save(update_fields=["status", "completed_at", "updated_at"])


# ======================================================
# Acciones (compromisos)
# ======================================================
class Action(TimeStampedModel):
    observation = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="actions")
    type = models.CharField("Tipo de acción", max_length=16)
    description = models.TextField("Descripción", blank=True, default="")
    responsible = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="observation_actions")
    due_at = models.DateTimeField("Fecha compromiso", null=True, blank=True)

    compliance = models.CharField("Cumplimiento", max_length=16, default="NO_APLICA")
    fulfilled_at = models.DateTimeField("Cumplido en", null=True, blank=True)

    # --- Manager ---
    objects = ActionManager()

    class Meta:
        db_table = "obs_action"
        verbose_name = "Acción"
        verbose_name_plural = "Acciones"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(name="ck_obsact_type_valid",
                                   check=models.Q(type__in=ACTION_TYPES)),
            models.CheckConstraint(name="ck_obsact_compliance_valid",
                                   check=models.Q(compliance__in=COMPLIANCE_VALUES)),
            models.CheckConstraint(
                name="ck_obsact_fulfilled_compliance",
                check=models.Q(compliance="NO_APLICA", fulfilled_at__isnull=True)
                      | (~models.Q(compliance="NO_APLICA") & models.Q(fulfilled_at__isnull=False)),
            ),
            models.CheckConstraint(
                name="ck_obsact_due_ge_created",
                check=models.Q(due_at__isnull=True) | models.Q(due_at__gte=models.F("created_at")),
            ),
        ]
        indexes = [
            models.Index(fields=["observation", "type"], name="ix_obsact_obs_type"),
            models.Index(fields=["due_at"], name="ix_obsact_due"),
        ]

    def __str__(self) -> str:
        return f"ACT#{self.id} obs={self.observation_id} {self.type}"

    def clean(self):
        if self.type not in ACTION_TYPES:
            raise ValidationError("Tipo de acción inválido.")
        if self.compliance not in COMPLIANCE_VALUES:
            raise ValidationError("Valor de cumplimiento inválido.")
        if self.compliance == "NO_APLICA" and self.fulfilled_at:
            raise ValidationError("NO_APLICA exige 'fulfilled_at' nulo.")
        if self.compliance != "NO_APLICA" and not self.fulfilled_at:
            raise ValidationError("Cumplimiento definido exige 'fulfilled_at' no nulo.")

    def mark_fulfilled(self, compliance: str = "TOTAL"):
        if compliance not in COMPLIANCE_VALUES:
            raise ValidationError("Valor de cumplimiento inválido.")
        self.compliance = compliance
        self.fulfilled_at = now_dt()
        self.save(update_fields=["compliance", "fulfilled_at", "updated_at"])


# ======================================================
# Derivaciones
# ======================================================
class Referral(TimeStampedModel):
    observation = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="referrals")
    type = models.CharField("Tipo de derivación", max_length=24)

    target_ct = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    target_id = models.PositiveIntegerField(null=True, blank=True)
    target_object = GenericForeignKey("target_ct", "target_id")

    notes = models.TextField("Notas", blank=True, default="")

    class Meta:
        db_table = "obs_referral"
        verbose_name = "Derivación"
        verbose_name_plural = "Derivaciones"
        constraints = [models.CheckConstraint(name="ck_obsref_type_valid",
                                              check=models.Q(type__in=REFERRAL_TYPES))]
        indexes = [
            models.Index(fields=["observation", "type"], name="ix_obsref_obs_type"),
            models.Index(fields=["target_ct", "target_id"], name="ix_obsref_target"),
        ]

    def __str__(self) -> str:
        return f"REF#{self.id} obs={self.observation_id} {self.type}"


# ======================================================
# Risk Snapshot
# ======================================================
class RiskSnapshot(TimeStampedModel):
    student = models.ForeignKey(get_student_model_label(), on_delete=models.CASCADE, related_name="risk_snapshots")
    period = models.ForeignKey(get_period_model_label(), on_delete=models.CASCADE, related_name="risk_snapshots")
    score = models.PositiveSmallIntegerField("Puntaje (0-100)", default=0)
    level = models.CharField("Nivel", max_length=8) 
    source = models.CharField("Fuente", max_length=32, default="MIXTO", help_text="Cálculo: ausencias/notas/observaciones.")
    updated_at = models.DateTimeField("Actualizado en", default=now_dt)

    class Meta:
        db_table = "obs_risk_snapshot"
        verbose_name = "Riesgo académico/convivencia"
        verbose_name_plural = "Riesgos académicos/convivencia"
        constraints = [
            models.CheckConstraint(name="ck_risk_score_0_100",
                                   check=models.Q(score__gte=0) & models.Q(score__lte=100)),
            models.CheckConstraint(name="ck_risk_level_valid",
                                   check=models.Q(level__in=("BAJO", "MEDIO", "ALTO"))),
        ]
        indexes = [
            models.Index(fields=["student", "period"], name="ix_risk_student_period"),
            models.Index(fields=["level"], name="ix_risk_level"),
            models.Index(fields=["updated_at"], name="ix_risk_updated"),
        ]
        unique_together = (("student", "period"),)

    def __str__(self):
        return f"RISK {self.student_id}/{self.period_id} → {self.level}({self.score})"
