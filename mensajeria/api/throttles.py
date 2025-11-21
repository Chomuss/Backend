from __future__ import annotations

from rest_framework.throttling import SimpleRateThrottle


class BurstThrottle(SimpleRateThrottle):
    """
    Ráfagas cortas para endpoints sensibles (/outbox, /enqueue, /webhook).
    Configura en DRF:
      REST_FRAMEWORK = {
        "DEFAULT_THROTTLE_RATES": {
            "mensajeria_burst": "30/min",
        }
      }
    """
    scope = "mensajeria_burst"

    def get_cache_key(self, request, view):
        ident = getattr(request.user, "id", None) or self.get_ident(request)
        return f"throttle:{self.scope}:{ident}"


class SustainedThrottle(SimpleRateThrottle):
    """
    Límite sostenido (protección de abuso).
      "mensajeria_sustained": "300/day"
    """
    scope = "mensajeria_sustained"

    def get_cache_key(self, request, view):
        ident = getattr(request.user, "id", None) or self.get_ident(request)
        return f"throttle:{self.scope}:{ident}"


class BulkThrottle(SimpleRateThrottle):
    """
    Para cargas masivas (enqueue masivo).
      "mensajeria_bulk": "60/hour"
    """
    scope = "mensajeria_bulk"

    def get_cache_key(self, request, view):
        ident = getattr(request.user, "id", None) or self.get_ident(request)
        return f"throttle:{self.scope}:{ident}"


class WebhookThrottle(SimpleRateThrottle):
    """
    Para ingestión de webhooks (si no vienen autenticados).
      "mensajeria_webhook": "100/min"
    """
    scope = "mensajeria_webhook"

    def get_cache_key(self, request, view):
        ident = self.get_ident(request)
        return f"throttle:{self.scope}:{ident}"
