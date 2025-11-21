from __future__ import annotations
from rest_framework.throttling import SimpleRateThrottle

class RenderThrottle(SimpleRateThrottle):
    scope = "document_render"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return f"throttle:{self.scope}:{request.user.id}"

class ExportThrottle(SimpleRateThrottle):
    scope = "document_export"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return f"throttle:{self.scope}:{request.user.id}"
