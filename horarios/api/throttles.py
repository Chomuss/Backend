from __future__ import annotations

from rest_framework.throttling import SimpleRateThrottle


class BulkAssignThrottle(SimpleRateThrottle):
    scope = "horarios_bulk"


class ExportThrottle(SimpleRateThrottle):
    scope = "horarios_export"


class ExceptionThrottle(SimpleRateThrottle):
    scope = "horarios_exc"
