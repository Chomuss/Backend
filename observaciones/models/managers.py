from __future__ import annotations
from typing import Any

from django.db import models
from django.utils import timezone

# =========================================================
# Constantes
# =========================================================
OBS_STATUS_CERRADA = "CERRADA"

FUP_PENDIENTE = "PENDIENTE"
FUP_CUMPLIDO = "CUMPLIDO"
FUP_CANCELADO = "CANCELADO"

SCOPE_EQUIPO_CURSO = "EQUIPO_CURSO"
SCOPE_INTERNAL = "INTERNAL"


# =========================================================
# Observation
# =========================================================
class ObservationQS(models.QuerySet):
    def open(self) -> "ObservationQS":
        return self.exclude(status=OBS_STATUS_CERRADA)

    def closed(self) -> "ObservationQS":
        return self.filter(status=OBS_STATUS_CERRADA)

    def overdue(self) -> "ObservationQS":
        _now = timezone.now()
        return self.filter(followups__status=FUP_PENDIENTE, followups__due_at__lt=_now).distinct()

    def mine(self, user: Any) -> "ObservationQS":
        if not user or not getattr(user, "is_authenticated", False):
            return self.none()
        return self.filter(
            models.Q(author=user) | models.Q(assigned_to=user) | models.Q(watchers=user)
        ).distinct()

    def guardian_visible(self) -> "ObservationQS":
        return self.filter(shared_with_guardians=True)

    def for_period(self, period: Any) -> "ObservationQS":
        pid = getattr(period, "id", period)
        return self.filter(period_id=pid) if pid else self

    def for_course(self, course: Any) -> "ObservationQS":
        cid = getattr(course, "id", course)
        return self.filter(course_id=cid) if cid else self

    def for_student(self, student: Any) -> "ObservationQS":
        sid = getattr(student, "id", student)
        return self.filter(student_id=sid)

    def assigned_to(self, user: Any) -> "ObservationQS":
        uid = getattr(user, "id", user)
        return self.filter(assigned_to_id=uid)

    def with_visibility(self, scope: str) -> "ObservationQS":
        return self.filter(visibility_scope=scope)

    def teacher_visible(self) -> "ObservationQS":
        """
        Visible para docentes/gestores: alcance de curso o interno institucional.
        """
        return self.filter(
            models.Q(visibility_scope=SCOPE_EQUIPO_CURSO) | models.Q(visibility_scope=SCOPE_INTERNAL)
        )

    def internal_only(self) -> "ObservationQS":
        return self.filter(visibility_scope=SCOPE_INTERNAL)


class ObservationManager(models.Manager):
    def get_queryset(self) -> ObservationQS: 
        return ObservationQS(self.model, using=self._db)

    def open(self) -> ObservationQS: return self.get_queryset().open()
    def closed(self) -> ObservationQS: return self.get_queryset().closed()
    def overdue(self) -> ObservationQS: return self.get_queryset().overdue()
    def mine(self, user: Any) -> ObservationQS: return self.get_queryset().mine(user)
    def guardian_visible(self) -> ObservationQS: return self.get_queryset().guardian_visible()
    def for_period(self, period: Any) -> ObservationQS: return self.get_queryset().for_period(period)
    def for_course(self, course: Any) -> ObservationQS: return self.get_queryset().for_course(course)
    def for_student(self, student: Any) -> ObservationQS: return self.get_queryset().for_student(student)
    def assigned_to(self, user: Any) -> ObservationQS: return self.get_queryset().assigned_to(user)


# =========================================================
# FollowUps QuerySet / Manager
# =========================================================
class FollowUpQS(models.QuerySet):
    def pending(self) -> "FollowUpQS": return self.filter(status=FUP_PENDIENTE)
    def done(self) -> "FollowUpQS": return self.filter(status=FUP_CUMPLIDO)
    def canceled(self) -> "FollowUpQS": return self.filter(status=FUP_CANCELADO)

    def due_today(self) -> "FollowUpQS":
        _now = timezone.now()
        start = _now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start.replace(hour=23, minute=59, second=59, microsecond=999_999)
        return self.filter(status=FUP_PENDIENTE, due_at__range=(start, end))

    def overdue(self) -> "FollowUpQS":
        return self.filter(status=FUP_PENDIENTE, due_at__lt=timezone.now())


class FollowUpManager(models.Manager):
    def get_queryset(self) -> FollowUpQS: 
        return FollowUpQS(self.model, using=self._db)

    def pending(self) -> FollowUpQS: return self.get_queryset().pending()
    def due_today(self) -> FollowUpQS: return self.get_queryset().due_today()
    def overdue(self) -> FollowUpQS: return self.get_queryset().overdue()


# =========================================================
# Actions QuerySet / Manager
# =========================================================
class ActionQS(models.QuerySet):
    def pending(self) -> "ActionQS": return self.filter(fulfilled_at__isnull=True)
    def fulfilled(self) -> "ActionQS": return self.filter(fulfilled_at__isnull=False)

    def due_today(self) -> "ActionQS":
        _now = timezone.now()
        start = _now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start.replace(hour=23, minute=59, second=59, microsecond=999_999)
        return self.filter(fulfilled_at__isnull=True, due_at__range=(start, end))

    def overdue(self) -> "ActionQS":
        return self.filter(fulfilled_at__isnull=True, due_at__lt=timezone.now())


class ActionManager(models.Manager):
    def get_queryset(self) -> ActionQS: 
        return ActionQS(self.model, using=self._db)

    def pending(self) -> ActionQS: return self.get_queryset().pending()
    def fulfilled(self) -> ActionQS: return self.get_queryset().fulfilled()
    def overdue(self) -> ActionQS: return self.get_queryset().overdue()


# =========================================================
# (Opcional) RiskSnapshot helpers
# =========================================================
class RiskSnapshotQS(models.QuerySet):
    def for_period(self, period: Any) -> "RiskSnapshotQS":
        pid = getattr(period, "id", period)
        return self.filter(period_id=pid) if pid else self

    def for_student(self, student: Any) -> "RiskSnapshotQS":
        sid = getattr(student, "id", student)
        return self.filter(student_id=sid)

    def high(self) -> "RiskSnapshotQS":
        return self.filter(level="ALTO")

    def medium(self) -> "RiskSnapshotQS":
        return self.filter(level="MEDIO")

    def low(self) -> "RiskSnapshotQS":
        return self.filter(level="BAJO")


class RiskSnapshotManager(models.Manager):
    def get_queryset(self) -> RiskSnapshotQS: 
        return RiskSnapshotQS(self.model, using=self._db)

    def for_period(self, period: Any) -> RiskSnapshotQS: return self.get_queryset().for_period(period)
    def for_student(self, student: Any) -> RiskSnapshotQS: return self.get_queryset().for_student(student)
    def high(self) -> RiskSnapshotQS: return self.get_queryset().high()
    def medium(self) -> RiskSnapshotQS: return self.get_queryset().medium()
    def low(self) -> RiskSnapshotQS: return self.get_queryset().low()
