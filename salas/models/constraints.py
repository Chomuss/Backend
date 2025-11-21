from __future__ import annotations

from django.db import models

# =========================
# Catálogos
# =========================
SPACE_KINDS = ("CLASSROOM", "LAB", "MEETING", "HALL", "OFFICE", "OTHER")
BOOKING_STATUSES = ("REQUESTED", "CONFIRMED", "CANCELLED", "COMPLETED", "NO_SHOW")
OCCUPANCY_SOURCES = ("SCHEDULE", "MANUAL", "SENSOR")
EQUIPMENT_TYPES = ("PROJECTOR", "TV", "WHITEBOARD", "COMPUTER", "MIC", "SPEAKERS", "CAMERA", "AC", "OTHER")

# =========================
# Space
# =========================
SPACE_CONSTRAINTS = [
    models.CheckConstraint(
        check=models.Q(capacity__gte=0),
        name="ck_space_capacity_nonneg",
        violation_error_message="capacity debe ser >= 0",
    ),
    models.CheckConstraint(
        check=models.Q(kind__in=SPACE_KINDS),
        name="ck_space_kind_valid",
        violation_error_message="kind inválido",
    ),
]
SPACE_INDEXES = [
    models.Index(fields=["is_active"], name="ix_space_active"),
    models.Index(fields=["kind"], name="ix_space_kind"),
    models.Index(fields=["building", "floor"], name="ix_space_building_floor"),
]

# =========================
# SpaceLayout
# =========================
LAYOUT_CONSTRAINTS = [
    models.CheckConstraint(
        check=models.Q(seats__gte=0),
        name="ck_layout_seats_nonneg",
        violation_error_message="seats debe ser >= 0",
    ),
]
LAYOUT_INDEXES = [
    models.Index(fields=["space", "is_default"], name="ix_layout_default"),
]

# =========================
# SpaceEquipment
# =========================
EQUIPMENT_CONSTRAINTS = [
    models.CheckConstraint(
        check=models.Q(type__in=EQUIPMENT_TYPES),
        name="ck_equipment_type_valid",
        violation_error_message="type inválido",
    ),
    models.CheckConstraint(
        check=models.Q(count__gte=0),
        name="ck_equipment_count_nonneg",
        violation_error_message="count debe ser >= 0",
    ),
]
EQUIPMENT_INDEXES = [
    models.Index(fields=["space", "type"], name="ix_equipment_space_type"),
]

# =========================
# Booking
# =========================
BOOKING_CONSTRAINTS = [
    models.CheckConstraint(
        check=models.Q(start_at__lt=models.F("end_at")),
        name="ck_booking_window_valid",
        violation_error_message="start_at debe ser < end_at",
    ),
    models.CheckConstraint(
        check=models.Q(status__in=BOOKING_STATUSES),
        name="ck_booking_status_valid",
        violation_error_message="status inválido",
    ),
    models.CheckConstraint(
        check=models.Q(occupant_count__gte=0),
        name="ck_booking_occupant_nonneg",
        violation_error_message="occupant_count debe ser >= 0",
    ),
]
BOOKING_INDEXES = [
    models.Index(fields=["space", "start_at", "end_at"], name="ix_booking_space_window"),
    models.Index(fields=["status"], name="ix_booking_status"),
    models.Index(fields=["created_by", "start_at"], name="ix_booking_creator_start"),
]

# =========================
# OccupancyLog
# =========================
OCCLOG_CONSTRAINTS = [
    models.CheckConstraint(
        check=models.Q(start_at__lt=models.F("end_at")),
        name="ck_occlog_window_valid",
        violation_error_message="start_at debe ser < end_at",
    ),
    models.CheckConstraint(
        check=models.Q(source__in=OCCUPANCY_SOURCES),
        name="ck_occlog_source_valid",
        violation_error_message="source inválido",
    ),
    models.CheckConstraint(
        check=models.Q(measured_count__gte=0),
        name="ck_occlog_measured_nonneg",
        violation_error_message="measured_count debe ser >= 0",
    ),
]
OCCLOG_INDEXES = [
    models.Index(fields=["space", "start_at", "end_at"], name="ix_occlog_space_window"),
    models.Index(fields=["source"], name="ix_occlog_source"),
]

# =========================
# SpaceClosure
# =========================
CLOSURE_CONSTRAINTS = [
    models.CheckConstraint(
        check=models.Q(starts_at__lt=models.F("ends_at")),
        name="ck_closure_window_valid",
        violation_error_message="starts_at debe ser < ends_at",
    ),
]
CLOSURE_INDEXES = [
    models.Index(fields=["space", "starts_at", "ends_at"], name="ix_closure_space_window"),
    models.Index(fields=["created_at"], name="ix_closure_created"),
]
