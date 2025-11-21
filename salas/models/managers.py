from __future__ import annotations

from django.db import models
from django.utils import timezone


# =========================
# QuerySets
# =========================
class SpaceQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True, is_deleted=False)

    def of_kind(self, kind: str):
        return self.filter(kind=kind)

    def search(self, q: str):
        v = (q or "").strip()
        if not v:
            return self
        return self.filter(models.Q(code__icontains=v) | models.Q(name__icontains=v) | models.Q(building__icontains=v))


class BookingQuerySet(models.QuerySet):
    def upcoming(self):
        return self.filter(end_at__gte=timezone.now())

    def for_space(self, space_id: int):
        return self.filter(space_id=space_id)

    def with_status(self, *statuses: str):
        return self.filter(status__in=list(statuses))

    def overlapping(self, *, space_id: int, start_at, end_at):
        """
        Devuelve reservas que se solapan con [start_at, end_at)
        """
        return self.filter(
            space_id=space_id,
            start_at__lt=end_at,
            end_at__gt=start_at,
        )

    def active_window(self, when=None):
        when = when or timezone.now()
        return self.filter(start_at__lte=when, end_at__gte=when)


class LayoutQuerySet(models.QuerySet):
    def for_space(self, space_id: int):
        return self.filter(space_id=space_id)

    def defaults(self):
        return self.filter(is_default=True)


class EquipmentQuerySet(models.QuerySet):
    def for_space(self, space_id: int):
        return self.filter(space_id=space_id)

    def of_type(self, type_code: str):
        return self.filter(type=type_code)


class OccupancyLogQuerySet(models.QuerySet):
    def for_space(self, space_id: int):
        return self.filter(space_id=space_id)

    def within(self, start_at, end_at):
        return self.filter(start_at__lt=end_at, end_at__gt=start_at)

    def by_source(self, source: str):
        return self.filter(source=source)


class ClosureQuerySet(models.QuerySet):
    def for_space(self, space_id: int):
        return self.filter(space_id=space_id)

    def active_now(self, when=None):
        when = when or timezone.now()
        return self.filter(starts_at__lte=when, ends_at__gte=when, is_deleted=False)


# =========================
# Managers
# =========================
class SpaceManager(models.Manager.from_queryset(SpaceQuerySet)):
    pass


class BookingManager(models.Manager.from_queryset(BookingQuerySet)):
    pass


class LayoutManager(models.Manager.from_queryset(LayoutQuerySet)):
    pass


class EquipmentManager(models.Manager.from_queryset(EquipmentQuerySet)):
    pass


class OccupancyLogManager(models.Manager.from_queryset(OccupancyLogQuerySet)):
    pass


class ClosureManager(models.Manager.from_queryset(ClosureQuerySet)):
    pass
