from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from .managers import (
    SpaceManager,
    BookingManager,
    LayoutManager,
    EquipmentManager,
    OccupancyLogManager,
    ClosureManager,
)
from .constraints import (
    SPACE_KINDS,
    BOOKING_STATUSES,
    OCCUPANCY_SOURCES,
    EQUIPMENT_TYPES,
    SPACE_CONSTRAINTS,
    SPACE_INDEXES,
    LAYOUT_CONSTRAINTS,
    LAYOUT_INDEXES,
    EQUIPMENT_CONSTRAINTS,
    EQUIPMENT_INDEXES,
    BOOKING_CONSTRAINTS,
    BOOKING_INDEXES,
    OCCLOG_CONSTRAINTS,
    OCCLOG_INDEXES,
    CLOSURE_CONSTRAINTS,
    CLOSURE_INDEXES,
)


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
# Tags sencillos
# =========================
class SpaceTag(TimeStampedModel):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=64, unique=True)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "room_tag"
        ordering = ("name",)
        indexes = [
            models.Index(fields=["active"], name="ix_roomtag_active"),
        ]

    def __str__(self) -> str:
        return self.name


# =========================
# Space (sala/espacio físico)
# =========================
class Space(TimeStampedModel, SoftDeleteModel):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=140)
    kind = models.CharField(max_length=12, default="CLASSROOM") 
    building = models.CharField(max_length=80, blank=True, default="")
    floor = models.CharField(max_length=20, blank=True, default="")
    capacity = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    features = models.JSONField(default=dict, blank=True) 
    notes = models.TextField(blank=True, default="")

    tags = models.ManyToManyField(SpaceTag, blank=True, related_name="spaces")

    objects = SpaceManager()

    class Meta:
        db_table = "room_space"
        ordering = ("code",)
        constraints = SPACE_CONSTRAINTS
        indexes = SPACE_INDEXES

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"

    def clean(self):
        if self.kind not in SPACE_KINDS:
            raise ValidationError("kind inválido para Space.")

    @property
    def label(self) -> str:
        loc = " – ".join([x for x in [self.building, self.floor] if x])
        return f"{self.name} ({self.code})" + (f" · {loc}" if loc else "")


# =========================
# Distribuciones (layouts)
# =========================
class SpaceLayout(TimeStampedModel):
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name="layouts")
    code = models.SlugField(max_length=40)  
    name = models.CharField(max_length=120)
    seats = models.PositiveIntegerField(default=0)  
    layout_map = models.JSONField(default=dict, blank=True)  
    is_default = models.BooleanField(default=False)

    objects = LayoutManager()

    class Meta:
        db_table = "room_layout"
        ordering = ("space", "code")
        constraints = LAYOUT_CONSTRAINTS
        indexes = LAYOUT_INDEXES
        unique_together = (("space", "code"),)

    def __str__(self) -> str:
        return f"{self.space.code}:{self.code}"


# =========================
# Equipamiento por sala
# =========================
class SpaceEquipment(TimeStampedModel):
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name="equipment")
    type = models.CharField(max_length=20, default="OTHER")  # validado por constraint
    name = models.CharField(max_length=120, blank=True, default="")
    count = models.PositiveIntegerField(default=1)
    notes = models.CharField(max_length=200, blank=True, default="")

    objects = EquipmentManager()

    class Meta:
        db_table = "room_equipment"
        ordering = ("space", "type", "name")
        constraints = EQUIPMENT_CONSTRAINTS
        indexes = EQUIPMENT_INDEXES
        unique_together = (("space", "type", "name"),)

    def __str__(self) -> str:
        return f"{self.space.code}:{self.type} x{self.count}"

    def clean(self):
        if self.type not in EQUIPMENT_TYPES:
            raise ValidationError("type inválido para SpaceEquipment.")


# =========================
# Bloqueos/Cierres de sala
# =========================
class SpaceClosure(TimeStampedModel, SoftDeleteModel):
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name="closures")
    reason = models.CharField(max_length=200, blank=True, default="")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()

    objects = ClosureManager()

    class Meta:
        db_table = "room_closure"
        ordering = ("-starts_at", "-id")
        constraints = CLOSURE_CONSTRAINTS
        indexes = CLOSURE_INDEXES

    def __str__(self) -> str:
        return f"CLOSE {self.space.code} [{self.starts_at} – {self.ends_at}]"


# =========================
# Reservas
# =========================
class Booking(TimeStampedModel, SoftDeleteModel):
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name="bookings")
    title = models.CharField(max_length=160)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()

    status = models.CharField(max_length=12, default="REQUESTED")  # validado por constraint
    purpose = models.CharField(max_length=160, blank=True, default="")
    occupant_count = models.PositiveIntegerField(default=0)
    layout = models.ForeignKey(SpaceLayout, on_delete=models.SET_NULL, null=True, blank=True, related_name="bookings")

    external_ref = models.CharField(max_length=160, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="room_bookings_created"
    )

    objects = BookingManager()

    class Meta:
        db_table = "room_booking"
        ordering = ("-start_at", "-id")
        constraints = BOOKING_CONSTRAINTS
        indexes = BOOKING_INDEXES

    def __str__(self) -> str:
        return f"{self.space.code} · {self.title} [{self.start_at:%Y-%m-%d %H:%M} → {self.end_at:%H:%M}]"

    def clean(self):
        if self.status not in BOOKING_STATUSES:
            raise ValidationError("status inválido para Booking.")
        if self.start_at and self.end_at and self.start_at >= self.end_at:
            raise ValidationError("La ventana temporal es inválida.")

    # Helpers de estado
    def mark_confirmed(self):
        self.status = "CONFIRMED"
        self.save(update_fields=["status", "updated_at"])

    def mark_cancelled(self, reason: str = ""):
        self.status = "CANCELLED"
        if reason:
            self.purpose = (self.purpose + f" · Cancel: {reason}")[:160]
        self.save(update_fields=["status", "purpose", "updated_at"])

    def mark_completed(self):
        self.status = "COMPLETED"
        self.save(update_fields=["status", "updated_at"])


# =========================
# Ocupación real (logs)
# =========================
class OccupancyLog(TimeStampedModel):
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name="occupancy")
    booking = models.ForeignKey(Booking, on_delete=models.SET_NULL, null=True, blank=True, related_name="occupancy_logs")

    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    measured_count = models.PositiveIntegerField(default=0)

    source = models.CharField(max_length=12, default="MANUAL")  
    notes = models.CharField(max_length=200, blank=True, default="")

    objects = OccupancyLogManager()

    class Meta:
        db_table = "room_occupancy"
        ordering = ("-start_at", "-id")
        constraints = OCCLOG_CONSTRAINTS
        indexes = OCCLOG_INDEXES

    def __str__(self) -> str:
        return f"OCC {self.space.code} [{self.start_at:%Y-%m-%d %H:%M} – {self.end_at:%H:%M}]"

    def clean(self):
        if self.source not in OCCUPANCY_SOURCES:
            raise ValidationError("source inválido para OccupancyLog.")
        if self.start_at and self.end_at and self.start_at >= self.end_at:
            raise ValidationError("La ventana temporal es inválida.")

    @transaction.atomic
    def clip_to_booking(self) -> "OccupancyLog":
        """
        Si hay booking asociado, recorta el log a la ventana útil del booking.
        """
        if not self.booking_id:
            return self
        b = self.booking
        if not b:
            return self
        new_start = max(self.start_at, b.start_at)
        new_end = min(self.end_at, b.end_at)
        if new_start < new_end:
            self.start_at = new_start
            self.end_at = new_end
            self.save(update_fields=["start_at", "end_at", "updated_at"])
        return self
