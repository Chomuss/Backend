from __future__ import annotations

from typing import Optional

from django.conf import settings
from rest_framework.throttling import SimpleRateThrottle


class _BaseNamedRateThrottle(SimpleRateThrottle):
    """
    Throttle con fallback de rate por clase si no está definida en
    DRF['DEFAULT_THROTTLE_RATES'][scope].
    """

    scope: str = ""
    default_rate: Optional[str] = None

    def get_rate(self):
        rates = getattr(settings, "REST_FRAMEWORK", {}).get("DEFAULT_THROTTLE_RATES", {}) or {}
        rate = rates.get(self.scope)
        return rate or self.default_rate


class EnrollThrottle(_BaseNamedRateThrottle):
    scope = "matriculas_enroll"
    default_rate = "30/min"


class EndThrottle(_BaseNamedRateThrottle):
    scope = "matriculas_end"
    default_rate = "30/min"


class TransferThrottle(_BaseNamedRateThrottle):
    scope = "matriculas_transfer"
    default_rate = "20/min"


class BulkThrottle(_BaseNamedRateThrottle):
    scope = "matriculas_bulk"
    default_rate = "8/min"


class ClosePeriodThrottle(_BaseNamedRateThrottle):
    scope = "matriculas_close_period"
    default_rate = "4/hour"
