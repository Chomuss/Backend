from __future__ import annotations

from hashlib import sha256

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from ..models.managers import (
    AuditEventManager,
    AuditChangeManager,
    AuditDailyStatManager,
)

# =============================================================================
# Constantes
# =============================================================================
AUDIT_VERBS = (
    "CREATE", "UPDATE", "DELETE", "READ", "EXPORT", "IMPORT",
    "ASSIGN", "UNASSIGN", "LOGIN", "LOGOUT",
    "CLOSE", "REOPEN", "SHARE", "ATTACH", "DETACH",
    "BULK_UPDATE", "STATUS_CHANGE", "RECALCULATE",
)
AUDIT_OUTCOMES = ("SUCCESS", "DENIED", "ERROR")
AUDIT_SEVERITIES = ("INFO", "WARNING", "ERROR", "CRITICAL")


# =============================================================================
# Abstracciones base
# =============================================================================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteModel(models.Model):
    """Soft delete. Para borrar definitivo usa .hard_delete()."""
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False):
        if self.is_deleted:
            return
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at"])

    def hard_delete(self, using=None):
        super().delete(using=using) 


# =============================================================================
# Evento de auditoría
# =============================================================================
class AuditEvent(TimeStampedModel, SoftDeleteModel):
    """
    Registro inmutable de acciones relevantes.
    Evita depender de choices; se valida con constraints y en .clean().
    """
    # Contexto general
    occurred_at = models.DateTimeField("Ocurrió en", default=timezone.now, db_index=True)
    app = models.CharField("Aplicación", max_length=40, default="", db_index=True)
    verb = models.CharField("Acción", max_length=24, default="READ", db_index=True)
    outcome = models.CharField("Resultado", max_length=12, default="SUCCESS", db_index=True)
    severity = models.CharField("Severidad", max_length=12, default="INFO", db_index=True)

    # Actor (denormalizamos username/email para búsquedas históricas)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_events"
    )
    actor_username = models.CharField(max_length=150, blank=True, default="", db_index=True)
    actor_email = models.CharField(max_length=254, blank=True, default="")

    # Target (objeto principal afectado)
    target_ct = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    target_id = models.PositiveIntegerField(null=True, blank=True, db_index=True)
    target = GenericForeignKey("target_ct", "target_id")
    object_repr = models.CharField("Representación del objeto", max_length=200, blank=True, default="", db_index=True)

    # Secundario (p.ej. padre/relacionado)
    related_ct = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    related_id = models.PositiveIntegerField(null=True, blank=True)

    # Request/cliente
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True, default="")
    request_id = models.CharField(max_length=64, blank=True, default="", db_index=True)
    batch_id = models.CharField(max_length=64, blank=True, default="", db_index=True)

    # Datos adicionales
    tags = models.JSONField(default=list, blank=True)    
    context = models.JSONField(default=dict, blank=True)    
    diffs = models.JSONField(default=list, blank=True)      

    # Para deduplicación/agrupación
    fingerprint = models.CharField(max_length=64, blank=True, default="", db_index=True)

    objects = AuditEventManager()

    class Meta:
        db_table = "aud_event"
        ordering = ("-occurred_at", "-id")
        indexes = [
            models.Index(fields=["app", "verb"], name="ix_aud_app_verb"),
            models.Index(fields=["outcome", "severity"], name="ix_aud_outcome_sev"),
            models.Index(fields=["target_ct", "target_id"], name="ix_aud_target"),
            models.Index(fields=["related_ct", "related_id"], name="ix_aud_related"),
            models.Index(fields=["created_at"], name="ix_aud_created"),
        ]
        constraints = [
            models.CheckConstraint(name="ck_aud_verb_valid", check=models.Q(verb__in=AUDIT_VERBS)),
            models.CheckConstraint(name="ck_aud_outcome_valid", check=models.Q(outcome__in=AUDIT_OUTCOMES)),
            models.CheckConstraint(name="ck_aud_severity_valid", check=models.Q(severity__in=AUDIT_SEVERITIES)),
        ]

    def __str__(self) -> str:
        who = self.actor_username or f"user:{self.actor_id}" if self.actor_id else "anon"
        return f"[{self.app}] {self.verb} {self.object_repr or self.target_id or '-'} by {who} @ {self.occurred_at:%Y-%m-%d %H:%M:%S}"

    # ---------------------------
    # Validaciones / normalización
    # ---------------------------
    def clean(self):
        if self.verb not in AUDIT_VERBS:
            raise ValidationError("Acción (verb) inválida.")
        if self.outcome not in AUDIT_OUTCOMES:
            raise ValidationError("Resultado (outcome) inválido.")
        if self.severity not in AUDIT_SEVERITIES:
            raise ValidationError("Severidad inválida.")

    def _ensure_denorm(self):
        if self.actor and not self.actor_username:
            self.actor_username = getattr(self.actor, "username", "") or self.actor_username
            self.actor_email = getattr(self.actor, "email", "") or self.actor_email
        if not self.object_repr and self.target_id:
            try:
                if self.target is not None:
                    self.object_repr = str(self.target)[:200]
            except Exception:
                pass

    def _compute_fingerprint(self) -> str:
        base = "|".join([
            self.app or "",
            self.verb or "",
            self.outcome or "",
            str(self.target_ct_id or 0),
            str(self.target_id or 0),
            str(self.actor_id or 0),
            (self.request_id or ""),
            (self.batch_id or ""),
            (self.object_repr or ""),
        ])
        return sha256(base.encode("utf-8")).hexdigest()

    def save(self, *args, **kwargs):
        self._ensure_denorm()
        if not self.fingerprint:
            self.fingerprint = self._compute_fingerprint()
        super().save(*args, **kwargs)


# =============================================================================
# Cambios de campo (diff estructurado)
# =============================================================================
class AuditChange(TimeStampedModel):
    event = models.ForeignKey(AuditEvent, on_delete=models.CASCADE, related_name="changes")
    field = models.CharField(max_length=80, db_index=True)
    old_value = models.TextField(blank=True, default="")
    new_value = models.TextField(blank=True, default="")
    data_type = models.CharField(max_length=32, blank=True, default="")

    objects = AuditChangeManager()

    class Meta:
        db_table = "aud_change"
        ordering = ("id",)
        indexes = [
            models.Index(fields=["event"], name="ix_audchg_event"),
            models.Index(fields=["field"], name="ix_audchg_field"),
        ]

    def __str__(self) -> str:
        return f"CHANGE {self.field}: {self.old_value[:24]} -> {self.new_value[:24]}"


# =============================================================================
# Estadísticos diarios
# =============================================================================
class AuditDailyStat(TimeStampedModel):
    date = models.DateField(db_index=True)
    app = models.CharField(max_length=40, default="", db_index=True)
    verb = models.CharField(max_length=24, default="READ", db_index=True)
    outcome = models.CharField(max_length=12, default="SUCCESS", db_index=True)
    count = models.PositiveIntegerField(default=0)

    objects = AuditDailyStatManager()

    class Meta:
        db_table = "aud_daily_stat"
        ordering = ("-date", "app", "verb", "outcome")
        constraints = [
            models.CheckConstraint(name="ck_audstat_verb_valid", check=models.Q(verb__in=AUDIT_VERBS)),
            models.CheckConstraint(name="ck_audstat_outcome_valid", check=models.Q(outcome__in=AUDIT_OUTCOMES)),
            models.CheckConstraint(name="ck_audstat_nonneg", check=models.Q(count__gte=0)),
        ]
        unique_together = (("date", "app", "verb", "outcome"),)

    def __str__(self) -> str:
        return f"{self.date} [{self.app}] {self.verb}/{self.outcome}: {self.count}"
