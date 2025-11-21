from __future__ import annotations

from rest_framework.throttling import SimpleRateThrottle


class InventoryExportThrottle(SimpleRateThrottle):
    """
    Limita endpoints de exportación masiva.
    """
    scope = "inventory_export"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return f"throttle:inventory_export:{request.user.id}"


class StockMoveThrottle(SimpleRateThrottle):
    """
    Evita spam de confirm/complete/cancel.
    """
    scope = "inventory_moves"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return f"throttle:inventory_moves:{request.user.id}"
