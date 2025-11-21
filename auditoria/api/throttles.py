from __future__ import annotations

from rest_framework.throttling import UserRateThrottle, SimpleRateThrottle


class _FallbackRateMixin:
    """
    Proporciona una rate por defecto si no está definida en settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'].
    """
    fallback_rate = "120/min"

    def get_rate(self):
        return super().get_rate() or self.fallback_rate


class SearchAuditThrottle(_FallbackRateMixin, UserRateThrottle):
    scope = "audit_search"
    fallback_rate = "180/min"


class IngestAuditThrottle(_FallbackRateMixin, UserRateThrottle):
    scope = "audit_ingest"
    fallback_rate = "60/min"


class ExportAuditThrottle(_FallbackRateMixin, UserRateThrottle):
    scope = "audit_export"
    fallback_rate = "30/min"

class ExportThrottle(SimpleRateThrottle):
    """
    Throttle específico para exportaciones de auditoría.
    Configura en settings:
      REST_FRAMEWORK = {
          "DEFAULT_THROTTLE_CLASSES": [...],
          "DEFAULT_THROTTLE_RATES": {
              "audit_export": "20/min",  # ejemplo
          },
      }
    """
    scope = "audit_export"

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = f"user-{request.user.pk}"
        else:
            ident = f"ip-{self.get_ident(request)}"
        return self.cache_format % {"scope": self.scope, "ident": ident}