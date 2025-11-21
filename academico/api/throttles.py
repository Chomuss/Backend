from __future__ import annotations

from django.conf import settings
from rest_framework.throttling import ScopedRateThrottle


class _BaseSensitiveScopedThrottle(ScopedRateThrottle):
    FALLBACK_RATES = {
        "academico.rollover": "2/day",       # Rollover de período rara vez
        "academico.bulk_assign": "30/min",   # Asignar docente a muchas secciones
        "academico.bulk_enroll": "200/hour", # Matrículas masivas
    }

    BYPASS_STAFF_DEFAULT = True

    def allow_request(self, request, view) -> bool:
        bypass_staff = getattr(settings, "ACADEMICO_THROTTLE_BYPASS_STAFF", self.BYPASS_STAFF_DEFAULT)
        user = getattr(request, "user", None)
        if bypass_staff and getattr(user, "is_authenticated", False) and (
            getattr(user, "is_superuser", False) or getattr(user, "is_staff", False)
        ):
            return True
        return super().allow_request(request, view)

    def get_rate(self) -> str | None:
        rate = super().get_rate()
        if rate:
            return rate
        return self.FALLBACK_RATES.get(self.scope, None)


class RolloverThrottle(_BaseSensitiveScopedThrottle):
    """
    Limita operaciones de 'rollover' (clonado de período/cursos/estructura).
    Scope: 'academico.rollover'
    """
    scope = "academico.rollover"


class BulkAssignThrottle(_BaseSensitiveScopedThrottle):
    """
    Limita 'bulk-assign' de docentes a múltiples CourseSubject.
    Scope: 'academico.bulk_assign'
    """
    scope = "academico.bulk_assign"


class BulkEnrollThrottle(_BaseSensitiveScopedThrottle):
    """
    Limita 'bulk-enroll' de estudiantes (matriculación masiva).
    Scope: 'academico.bulk_enroll'
    """
    scope = "academico.bulk_enroll"


__all__ = [
    "RolloverThrottle",
    "BulkAssignThrottle",
    "BulkEnrollThrottle",
]
