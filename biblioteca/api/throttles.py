from __future__ import annotations

from django.conf import settings
from rest_framework.throttling import UserRateThrottle


def _rate(setting_name: str, default: str) -> str:
    return getattr(settings, setting_name, default)


class ExportThrottle(UserRateThrottle):
    """
    Limita exportaciones (CSV/Excel/JSON).
    Ajustable vía settings.BIBLIO_EXPORT_RATE (ej. "10/min", "100/day").
    """
    scope = "biblio_export"
    rate = None 

    def get_rate(self):
        return _rate("BIBLIO_EXPORT_RATE", "20/min")


class HeavyOpThrottle(UserRateThrottle):
    """
    Operaciones pesadas: recomputes, masivos.
    Ajustable vía settings.BIBLIO_HEAVY_RATE.
    """
    scope = "biblio_heavy"

    def get_rate(self):
        return _rate("BIBLIO_HEAVY_RATE", "10/min")


class LoanOpsThrottle(UserRateThrottle):
    """
    Operaciones de circulación (crear préstamo, devolver, renovar).
    Ajustable vía settings.BIBLIO_LOAN_RATE.
    """
    scope = "biblio_loan"

    def get_rate(self):
        return _rate("BIBLIO_LOAN_RATE", "60/min")
