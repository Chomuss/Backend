from __future__ import annotations

from rest_framework.throttling import UserRateThrottle


class BulkThrottle(UserRateThrottle):
    """Para operaciones bulk (bulk-upsert, etc)."""
    scope = "asistencia_bulk"


class ExportThrottle(UserRateThrottle):
    """Para exportaciones CSV/XLSX."""
    scope = "asistencia_export"


class CloseSessionThrottle(UserRateThrottle):
    """Para cierre de sesiones (por si quieres limitar)."""
    scope = "asistencia_close"
