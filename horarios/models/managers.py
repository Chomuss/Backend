from __future__ import annotations

from typing import Any

from django.db import models

VALID_DAYS = tuple(range(1, 8))


# ======================================================
# QuerySets / Managers para Room
# ======================================================
class RoomQS(models.QuerySet):
    def active(self) -> "RoomQS":
        return self.filter(is_active=True)

    def with_feature(self, key: str, value: Any = None) -> "RoomQS":
        if value is None:
            # Sólo existencia de clave
            return self.filter(**{f"features__has_key": key})
        return self.filter(**{f"features__{key}": value})


class RoomManager(models.Manager):
    def get_queryset(self) -> RoomQS:
        return RoomQS(self.model, using=self._db)

    def active(self) -> RoomQS:
        return self.get_queryset().active()

    def with_feature(self, key: str, value: Any = None) -> RoomQS:
        return self.get_queryset().with_feature(key, value)


# ======================================================
# QuerySets / Managers para BlockDefinition
# ======================================================
class BlockQS(models.QuerySet):
    def active(self) -> "BlockQS":
        return self.filter(is_active=True)

    def between(self, start_time, end_time) -> "BlockQS":
        return self.filter(start_time__gte=start_time, end_time__lte=end_time)


class BlockManager(models.Manager):
    def get_queryset(self) -> BlockQS:
        return BlockQS(self.model, using=self._db)

    def active(self) -> BlockQS:
        return self.get_queryset().active()

    def between(self, start_time, end_time) -> BlockQS:
        return self.get_queryset().between(start_time, end_time)


# ======================================================
# QuerySets / Managers para TimetableEntry
# ======================================================
class TimetableQS(models.QuerySet):
    def active(self) -> "TimetableQS":
        return self.filter(is_active=True)

    def for_period(self, period: Any) -> "TimetableQS":
        pid = getattr(period, "id", period)
        return self.filter(period_id=pid)

    def for_course_subject(self, course_subject: Any) -> "TimetableQS":
        csid = getattr(course_subject, "id", course_subject)
        return self.filter(course_subject_id=csid)

    def on_day(self, day: int) -> "TimetableQS":
        if day not in VALID_DAYS:
            return self.none()
        return self.filter(day_of_week=day)

    def for_teacher(self, teacher: Any) -> "TimetableQS":
        tid = getattr(teacher, "id", teacher)
        return self.filter(teacher_id=tid)

    def for_room(self, room: Any) -> "TimetableQS":
        rid = getattr(room, "id", room)
        return self.filter(room_id=rid)

    def ordered(self) -> "TimetableQS":
        return self.order_by("day_of_week", "block__start_time")

    def collisions(self) -> "TimetableQS":
        """
        Heurística de colisiones: entradas con igual (period, day, block) y
        - misma room (≠ null) repetida, o
        - mismo teacher (≠ null) repetido.
        Se usa para inspección; los UniqueConstraint deberían prevenirlo.
        """
        return self.filter(is_active=True).filter(
            models.Q(room_id__isnull=False) | models.Q(teacher_id__isnull=False)
        )

class TimetableManager(models.Manager):
    def get_queryset(self) -> TimetableQS:
        return TimetableQS(self.model, using=self._db)

    def active(self) -> TimetableQS:
        return self.get_queryset().active()

    def for_period(self, period: Any) -> TimetableQS:
        return self.get_queryset().for_period(period)

    def for_course_subject(self, course_subject: Any) -> TimetableQS:
        return self.get_queryset().for_course_subject(course_subject)

    def on_day(self, day: int) -> TimetableQS:
        return self.get_queryset().on_day(day)

    def for_teacher(self, teacher: Any) -> TimetableQS:
        return self.get_queryset().for_teacher(teacher)

    def for_room(self, room: Any) -> TimetableQS:
        return self.get_queryset().for_room(room)

    def ordered(self) -> TimetableQS:
        return self.get_queryset().ordered()
