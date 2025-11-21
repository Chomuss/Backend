from __future__ import annotations

from typing import Optional

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from .managers import (
    DeviceManager,
    AppClientManager,
    UserPreferenceManager,
    ShortcutManager,
    FeedItemManager,
    FeedReadManager,
)
from .constraints import (
    PLATFORMS,
    DEVICE_STATUSES,
    PREF_SCOPES,
    FEED_PRIORITIES,
    FEED_TYPES,
    APPCLIENT_INDEXES,
    APPCLIENT_CONSTRAINTS,
    DEVICE_INDEXES,
    DEVICE_CONSTRAINTS,
    PREF_INDEXES,
    PREF_CONSTRAINTS,
    SHORTCUT_INDEXES,
    SHORTCUT_CONSTRAINTS,
    FEED_INDEXES,
    FEED_CONSTRAINTS,
    FEEDREAD_INDEXES,
    FEEDREAD_CONSTRAINTS,
)

User = get_user_model()


# =========================
# Bases
# =========================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteModel(models.Model):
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


# =========================
# Utilidades
# =========================
def _parse_version(v: str) -> tuple[int, int, int]:
    """
    Parsea '1.2.3' -> (1,2,3). Valores faltantes se asumen 0.
    """
    try:
        parts = (v or "").strip().split(".")
        nums = [int(x) for x in parts[:3]]
        while len(nums) < 3:
            nums.append(0)
        return tuple(nums[:3]) 
    except Exception:
        return (0, 0, 0)


def compare_semver(a: str, b: str) -> int:
    """
    Compara a vs b:
      <0 si a<b, 0 si a==b, >0 si a>b
    """
    pa, pb = _parse_version(a), _parse_version(b)
    if pa == pb:
        return 0
    return -1 if pa < pb else 1


# =========================
# App Client (metadatos de la app)
# =========================
class AppClient(TimeStampedModel, SoftDeleteModel):
    """
    Línea de app por plataforma (ej: Android/IOS/WEB) y paquete.
    Permite definir versión actual y mínima soportada (para forzar update).
    """
    platform = models.CharField(max_length=12, default="ANDROID")
    package_id = models.CharField(max_length=140, help_text="Ej: com.miescuela.app")
    current_version = models.CharField(max_length=20, default="1.0.0")
    min_supported_version = models.CharField(max_length=20, default="1.0.0")
    force_update = models.BooleanField(default=False)
    release_notes = models.TextField(blank=True, default="")

    objects = AppClientManager()

    class Meta:
        db_table = "pda_app_client"
        ordering = ("platform", "package_id")
        indexes = APPCLIENT_INDEXES
        constraints = APPCLIENT_CONSTRAINTS
        unique_together = (("platform", "package_id"),)

    def __str__(self) -> str:
        return f"{self.platform}:{self.package_id}@{self.current_version}"

    def clean(self):
        if self.platform not in PLATFORMS:
            raise ValidationError("Plataforma inválida.")

    # Helpers
    def requires_update(self, client_version: str) -> bool:
        return compare_semver(client_version, self.min_supported_version) < 0


# =========================
# Device
# =========================
def _default_meta():
    return {}

class Device(TimeStampedModel, SoftDeleteModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="devices"
    )
    platform = models.CharField(max_length=12, default="ANDROID")
    device_uid = models.CharField(max_length=140, unique=True, help_text="Identificador estable del dispositivo")
    name = models.CharField(max_length=120, blank=True, default="")
    brand = models.CharField(max_length=80, blank=True, default="")
    model = models.CharField(max_length=80, blank=True, default="")
    os_version = models.CharField(max_length=40, blank=True, default="")
    app_version = models.CharField(max_length=20, blank=True, default="")
    app_build = models.CharField(max_length=20, blank=True, default="")
    status = models.CharField(max_length=12, default="ACTIVE")

    push_token = models.CharField(max_length=300, blank=True, default="", help_text="FCM/APNs token")
    last_seen = models.DateTimeField(null=True, blank=True)
    last_ip = models.GenericIPAddressField(null=True, blank=True)
    meta = models.JSONField(default=_default_meta, blank=True)

    objects = DeviceManager()

    class Meta:
        db_table = "pda_device"
        ordering = ("-last_seen", "-id")
        indexes = DEVICE_INDEXES
        constraints = DEVICE_CONSTRAINTS

    def __str__(self) -> str:
        return f"{self.platform}#{self.device_uid} ({self.user_id or 'anon'})"

    def clean(self):
        if self.platform not in PLATFORMS:
            raise ValidationError("Plataforma inválida.")
        if self.status not in DEVICE_STATUSES:
            raise ValidationError("Estado de dispositivo inválido.")

    @transaction.atomic
    def mark_seen(self, *, ip: str | None = None, app_version: str | None = None):
        self.last_seen = timezone.now()
        if ip:
            self.last_ip = ip
        if app_version:
            self.app_version = app_version
        self.save(update_fields=["last_seen", "last_ip", "app_version", "updated_at"])

    def is_blocked(self) -> bool:
        return self.status == "BLOCKED"


# =========================
# Preferencias de usuario
# =========================
class UserPreference(TimeStampedModel, SoftDeleteModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pda_preferences"
    )
    scope = models.CharField(max_length=12, default="USER")
    key = models.CharField(max_length=80)
    value = models.JSONField(default=dict, blank=True)

    objects = UserPreferenceManager()

    class Meta:
        db_table = "pda_user_pref"
        ordering = ("user_id", "key")
        indexes = PREF_INDEXES
        constraints = PREF_CONSTRAINTS
        unique_together = (("user", "scope", "key"),)

    def __str__(self) -> str:
        return f"{self.user_id}:{self.key}"

    def clean(self):
        if self.scope not in PREF_SCOPES:
            raise ValidationError("Scope de preferencia inválido.")


# =========================
# Shortcuts (menú / accesos)
# =========================
class Shortcut(TimeStampedModel, SoftDeleteModel):
    slug = models.SlugField(max_length=64, unique=True)
    title = models.CharField(max_length=120)
    icon = models.CharField(max_length=80, blank=True, default="", help_text="Nombre de ícono (ej. lucide)")
    deeplink = models.CharField(max_length=240, blank=True, default="")
    url = models.URLField(blank=True, default="")
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    audience = models.JSONField(default=dict, blank=True) 

    objects = ShortcutManager()

    class Meta:
        db_table = "pda_shortcut"
        ordering = ("sort_order", "title")
        indexes = SHORTCUT_INDEXES
        constraints = SHORTCUT_CONSTRAINTS

    def __str__(self) -> str:
        return f"{self.slug} · {self.title}"


# =========================
# Feed de inicio
# =========================
class FeedItem(TimeStampedModel, SoftDeleteModel):
    type = models.CharField(max_length=16, default="CARD") 
    priority = models.CharField(max_length=10, default="NORMAL")  
    title = models.CharField(max_length=160, blank=True, default="")
    subtitle = models.CharField(max_length=200, blank=True, default="")
    body = models.TextField(blank=True, default="")
    payload = models.JSONField(default=dict, blank=True)
    audience = models.JSONField(default=dict, blank=True) 
    action_label = models.CharField(max_length=60, blank=True, default="")
    action_url = models.CharField(max_length=240, blank=True, default="")
    starts_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="feeditems_created"
    )

    objects = FeedItemManager()

    class Meta:
        db_table = "pda_feed_item"
        ordering = ("-priority", "-created_at", "-id")
        indexes = FEED_INDEXES
        constraints = FEED_CONSTRAINTS

    def __str__(self) -> str:
        return f"{self.type}:{self.title or self.id}"

    def clean(self):
        if self.priority not in FEED_PRIORITIES:
            raise ValidationError("Prioridad inválida.")
        if self.type not in FEED_TYPES:
            raise ValidationError("Tipo de feed inválido.")

    def is_active_now(self, when: Optional[timezone.datetime] = None) -> bool:
        when = when or timezone.now()
        if self.is_deleted:
            return False
        if self.starts_at and when < self.starts_at:
            return False
        if self.expires_at and when > self.expires_at:
            return False
        return True


class FeedRead(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="feed_reads")
    feed_item = models.ForeignKey(FeedItem, on_delete=models.CASCADE, related_name="reads")
    read_at = models.DateTimeField(null=True, blank=True)
    dismissed_at = models.DateTimeField(null=True, blank=True)
    pinned = models.BooleanField(default=False)

    objects = FeedReadManager()

    class Meta:
        db_table = "pda_feed_read"
        ordering = ("-created_at", "-id")
        indexes = FEEDREAD_INDEXES
        constraints = FEEDREAD_CONSTRAINTS
        unique_together = (("user", "feed_item"),)

    def __str__(self) -> str:
        return f"read:{self.user_id}:{self.feed_item_id}"

    @transaction.atomic
    def mark_read(self):
        self.read_at = timezone.now()
        self.save(update_fields=["read_at", "updated_at"])

    @transaction.atomic
    def dismiss(self):
        self.dismissed_at = timezone.now()
        self.save(update_fields=["dismissed_at", "updated_at"])
