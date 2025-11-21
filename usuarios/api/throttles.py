from __future__ import annotations

from rest_framework.throttling import SimpleRateThrottle


class LoginRateThrottle(SimpleRateThrottle):
    """
    Limita intentos de login (JWT o sesión).
    Usa el scope 'login' → configura en settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'].
    """
    scope = "login"

    def get_cache_key(self, request, view):
        ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class UserInviteRateThrottle(SimpleRateThrottle):
    """Rate-limit para endpoint de invitaciones."""
    scope = "user-invite"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class PasswordResetRateThrottle(SimpleRateThrottle):
    """Rate-limit para solicitud de reseteo de contraseña."""
    scope = "password-reset"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class UserWriteRateThrottle(SimpleRateThrottle):
    """
    Rate-limit para escrituras masivas de usuarios (create/update/delete).
    Puedes aplicarlo a acciones sensibles.
    """
    scope = "user-write"

    def get_cache_key(self, request, view):
        ident = request.user.pk if request.user and request.user.is_authenticated else self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
