from __future__ import annotations

from rest_framework.throttling import SimpleRateThrottle


class DeviceRegisterThrottle(SimpleRateThrottle):
    """
    Controla la tasa de registros/actualizaciones de dispositivos.
    Usa 'device_register' en DEFAULT_THROTTLE_RATES, por ejemplo:
      "device_register": "20/hour"
    """

    scope = "device_register"

    def get_cache_key(self, request, view):
        device_uid = (request.data.get("device_uid") or request.query_params.get("device_uid") or "").strip()
        if device_uid:
            ident = f"devreg:{device_uid}"
        else:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class FeedThrottle(SimpleRateThrottle):
    """
    Limita llamadas frecuentes a endpoints del feed (listar/ack).
    Usa 'feed' en DEFAULT_THROTTLE_RATES, por ejemplo:
      "feed": "60/min"
    """

    scope = "feed"

    def get_cache_key(self, request, view):
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            ident = f"feed:{user.id}"
        else:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
