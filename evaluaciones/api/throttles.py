from __future__ import annotations

from rest_framework.throttling import SimpleRateThrottle


class BulkThrottle(SimpleRateThrottle):
    """
    Límite para cargas masivas de notas.
    Configura en settings:
      REST_FRAMEWORK = {
        "DEFAULT_THROTTLE_RATES": {
           "eval_bulk": "60/min",       # ejemplo
        }
      }
    """
    scope = "eval_bulk"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return f"{self.scope}:{request.user.pk}"


class ExportThrottle(SimpleRateThrottle):
    """Throttle para exportaciones (CSV/XLSX) de evaluaciones/notas."""
    scope = "eval_export"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return self.get_ident(request)
        return f"{self.scope}:{request.user.pk}"


class ClosePeriodThrottle(SimpleRateThrottle):
    """Throttle conservador para cerrar/reabrir períodos."""
    scope = "eval_close_period"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return f"{self.scope}:{request.user.pk}"
