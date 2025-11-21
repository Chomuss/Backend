from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from .managers import (
    FeatureFlagManager,
    SystemSettingManager,
    BannerManager,
    MaintenanceManager,
    ApiTokenManager,
)

# =========================================================
# Constantes
# =========================================================
FF_ENVIRONMENTS = ("prod", "stage", "test", "dev")
SETTING_TYPES = ("STRING", "INT", "BOOL", "JSON", "LIST", "URL", "EMAIL", "SECRET")
BANNER_LEVELS = ("INFO", "SUCCESS", "WARNING", "ERROR")
MAINTENANCE_SCOPES = ("ALL", "READ_ONLY", "GRADES", "ATTENDANCE", "MESSAGING", "LIBRARY")


# =========================================================
# Abstracciones base
# =========================================================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteModel(models.Model):
    """Soft delete simple. Usa .hard_delete() para eliminar definitivamente."""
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


# =========================================================
# Feature Flags
# =========================================================
class FeatureFlag(TimeStampedModel, SoftDeleteModel):
    """
    Toggle de funcionalidades a nivel global/entorno con rollout porcentual.
    """
    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=140)
    description = models.TextField(blank=True, default="")
    environment = models.CharField(max_length=12, default="prod")  
    is_enabled = models.BooleanField(default=False)
    rollout_percentage = models.PositiveSmallIntegerField(default=100)  
    conditions = models.JSONField(default=dict, blank=True) 
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)

    objects = FeatureFlagManager()

    class Meta:
        db_table = "core_feature_flag"
        indexes = [
            models.Index(fields=["environment", "is_enabled"], name="ix_ff_env_enabled"),
            models.Index(fields=["starts_at", "ends_at"], name="ix_ff_window"),
        ]
        ordering = ("slug",)

    def __str__(self) -> str:
        return f"{self.slug} [{self.environment}]"

    def clean(self):
        if self.rollout_percentage < 0 or self.rollout_percentage > 100:
            raise ValidationError("rollout_percentage debe estar entre 0 y 100.")
        if self.starts_at and self.ends_at and self.starts_at >= self.ends_at:
            raise ValidationError("La ventana de vigencia es inválida (starts_at >= ends_at).")
        if self.environment not in FF_ENVIRONMENTS:
            raise ValidationError("environment inválido.")

    def is_active_now(self, when: Optional[timezone.datetime] = None) -> bool:
        if not self.is_enabled:
            return False
        when = when or timezone.now()
        if self.starts_at and when < self.starts_at:
            return False
        if self.ends_at and when > self.ends_at:
            return False
        return True


# =========================================================
# Parámetros del sistema
# =========================================================
class SystemSetting(TimeStampedModel, SoftDeleteModel):
    """
    Configuración centralizada, con tipado y valor JSON.
    key: única (case-sensitive).
    """
    key = models.CharField(max_length=80, unique=True)
    type = models.CharField(max_length=12, default="STRING") 
    value = models.JSONField(default=dict, blank=True)
    description = models.CharField(max_length=240, blank=True, default="")
    is_secret = models.BooleanField(default=False) 

    objects = SystemSettingManager()

    class Meta:
        db_table = "core_setting"
        indexes = [
            models.Index(fields=["type"], name="ix_set_type"),
            models.Index(fields=["created_at"], name="ix_set_created"),
        ]
        ordering = ("key",)

    def __str__(self) -> str:
        return f"{self.key}"

    def clean(self):
        if self.type not in SETTING_TYPES:
            raise ValidationError("type inválido.")
        v = self.value
        t = self.type
        try:
            if t == "STRING" and not isinstance(v, (str, type(None))):
                raise ValidationError("value debe ser string para type=STRING.")
            if t == "INT" and not (isinstance(v, int) or v is None):
                raise ValidationError("value debe ser int para type=INT.")
            if t == "BOOL" and not (isinstance(v, bool) or v is None):
                raise ValidationError("value debe ser bool para type=BOOL.")
            if t == "JSON" and not isinstance(v, (dict, list, type(None))):
                raise ValidationError("value debe ser objeto/lista para type=JSON.")
            if t == "LIST" and not (isinstance(v, list) or v is None):
                raise ValidationError("value debe ser lista para type=LIST.")
        except TypeError:
            raise ValidationError("value inválido para el tipo indicado.")

    def as_str(self, default: str = "") -> str:
        return "" if self.value is None else str(self.value)

    def as_int(self, default: int = 0) -> int:
        try:
            return int(self.value)
        except Exception:
            return default

    def as_bool(self, default: bool = False) -> bool:
        if isinstance(self.value, bool):
            return self.value
        if isinstance(self.value, str):
            return self.value.strip().lower() in {"1", "true", "t", "yes", "y", "si", "sí"}
        if isinstance(self.value, (int, float)):
            return bool(self.value)
        return default


# =========================================================
# Mensajes/Banners globales
# =========================================================
class BannerMessage(TimeStampedModel, SoftDeleteModel):
    title = models.CharField(max_length=140)
    message = models.TextField()
    level = models.CharField(max_length=16, default="INFO")
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_dismissible = models.BooleanField(default=True)
    audience = models.JSONField(default=dict, blank=True) 

    objects = BannerManager()

    class Meta:
        db_table = "core_banner"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["level"], name="ix_banner_level"),
            models.Index(fields=["starts_at", "ends_at"], name="ix_banner_window"),
        ]

    def __str__(self) -> str:
        return f"{self.level}: {self.title}"

    def clean(self):
        if self.level not in BANNER_LEVELS:
            raise ValidationError("level inválido.")
        if self.starts_at and self.ends_at and self.starts_at >= self.ends_at:
            raise ValidationError("Ventana inválida para el banner.")

    def is_active_now(self, when: Optional[timezone.datetime] = None) -> bool:
        when = when or timezone.now()
        if self.is_deleted:
            return False
        if self.starts_at and when < self.starts_at:
            return False
        if self.ends_at and when > self.ends_at:
            return False
        return True


# =========================================================
# Ventanas de mantenimiento
# =========================================================
class MaintenanceWindow(TimeStampedModel, SoftDeleteModel):
    scope = models.CharField(max_length=24, default="ALL") 
    reason = models.CharField(max_length=240, blank=True, default="")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()

    objects = MaintenanceManager()

    class Meta:
        db_table = "core_maintenance"
        ordering = ("-starts_at",)
        indexes = [
            models.Index(fields=["scope"], name="ix_maint_scope"),
            models.Index(fields=["starts_at", "ends_at"], name="ix_maint_window"),
        ]

    def __str__(self) -> str:
        return f"{self.scope} {self.starts_at:%Y-%m-%d %H:%M} → {self.ends_at:%Y-%m-%d %H:%M}"

    def clean(self):
        if self.scope not in MAINTENANCE_SCOPES:
            raise ValidationError("scope inválido.")
        if not self.starts_at or not self.ends_at or self.starts_at >= self.ends_at:
            raise ValidationError("Intervalo de mantenimiento inválido.")

    def is_active_now(self, when: Optional[timezone.datetime] = None) -> bool:
        when = when or timezone.now()
        return self.starts_at <= when <= self.ends_at and not self.is_deleted


# =========================================================
# Lock/Mutex simple para trabajos en background
# =========================================================
class CoreLock(TimeStampedModel):
    """
    Bloqueo por nombre con TTL.
    Útil para evitar ejecuciones concurrentes de tareas programadas.
    """
    name = models.CharField(max_length=80, unique=True)
    acquired_by = models.CharField(max_length=120) 
    acquired_at = models.DateTimeField(auto_now_add=True)
    ttl_seconds = models.PositiveIntegerField(default=300)

    class Meta:
        db_table = "core_lock"
        indexes = [
            models.Index(fields=["acquired_at"], name="ix_lock_when"),
        ]

    @dataclass
    class AcquireResult:
        ok: bool
        detail: str = ""

    @transaction.atomic
    def refresh(self, ttl_seconds: Optional[int] = None):
        if ttl_seconds is not None:
            self.ttl_seconds = int(ttl_seconds)
        self.acquired_at = timezone.now()
        self.save(update_fields=["ttl_seconds", "acquired_at", "updated_at"])

    @staticmethod
    @transaction.atomic
    def try_acquire(name: str, owner: str, ttl_seconds: int = 300) -> "CoreLock.AcquireResult":
        now = timezone.now()
        stale_before = now - timedelta(seconds=ttl_seconds)
        try:
            lock = CoreLock.objects.select_for_update().get(name=name)
            if lock.acquired_at >= stale_before:
                return CoreLock.AcquireResult(ok=False, detail="Lock en uso.")
            lock.acquired_by = owner
            lock.acquired_at = now
            lock.ttl_seconds = ttl_seconds
            lock.save(update_fields=["acquired_by", "acquired_at", "ttl_seconds", "updated_at"])
            return CoreLock.AcquireResult(ok=True, detail="Lock reasignado.")
        except CoreLock.DoesNotExist:
            CoreLock.objects.create(name=name, acquired_by=owner, ttl_seconds=ttl_seconds)
            return CoreLock.AcquireResult(ok=True, detail="Lock adquirido.")

    @staticmethod
    @transaction.atomic
    def release(name: str, owner: Optional[str] = None) -> bool:
        try:
            lock = CoreLock.objects.select_for_update().get(name=name)
        except CoreLock.DoesNotExist:
            return True
        if owner and lock.acquired_by != owner:
            return False
        lock.delete()
        return True


# =========================================================
# API Tokens internos (no expone secretos en texto plano)
# =========================================================
class ApiToken(TimeStampedModel, SoftDeleteModel):
    name = models.CharField(max_length=120)
    scope = models.CharField(max_length=32, default="INTERNAL")  
    key_hash = models.CharField(max_length=128, unique=True)
    last4 = models.CharField(max_length=8, default="", help_text="Solo para display.")
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="api_tokens_created"
    )
    last_used_at = models.DateTimeField(null=True, blank=True)
    last_used_by = models.CharField(max_length=140, blank=True, default="")

    objects = ApiTokenManager()

    class Meta:
        db_table = "core_api_token"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["scope", "is_active"], name="ix_token_scope_active"),
            models.Index(fields=["expires_at"], name="ix_token_exp"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.last4 or '****'})"

    def is_valid_now(self) -> bool:
        if not self.is_active or self.is_deleted:
            return False
        if self.expires_at and timezone.now() > self.expires_at:
            return False
        return True
