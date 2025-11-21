from __future__ import annotations

from rest_framework.throttling import SimpleRateThrottle


class AdminWriteThrottle(SimpleRateThrottle):
    scope = "admin_write"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return f"admin_write:{request.user.id}"

class FlagChangeThrottle(SimpleRateThrottle):
    scope = "flag_change"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return f"flag_change:{request.user.id}"

class TokenOpsThrottle(SimpleRateThrottle):
    scope = "token_ops"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return f"token_ops:{request.user.id}"

class ExportThrottle(SimpleRateThrottle):
    scope = "core_export"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return f"core_export:{request.user.id}"

class MaintenanceOpsThrottle(SimpleRateThrottle):
    scope = "maintenance_ops"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return f"maintenance_ops:{request.user.id}"
