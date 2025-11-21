from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

from policies import (
    can_view_inventory,
    can_manage_catalog,
    can_move_stock,
    can_adjust_inventory,
    can_manage_reservations,
)



class InventoryAccessPermission(BasePermission):
    """
    Lectura: usuarios autenticados (can_view_inventory).
    Escritura: según el tipo de recurso/acción. El ViewSet debe establecer 'permission_map'
    como dict(action -> checker), ej:
        permission_map = {
            "create": can_manage_catalog,
            "update": can_manage_catalog,
            "partial_update": can_manage_catalog,
            "destroy": can_manage_catalog,
            "confirm": can_move_stock,
            "cancel": can_move_stock,
            "complete": can_move_stock,
            "add_line": can_adjust_inventory,
            "close": can_adjust_inventory,
            "fulfill": can_manage_reservations,
            "open": can_adjust_inventory,
        }
    Si no hay mapeo, cae en: SAFE_METHODS -> view, mutación -> catalog.
    """

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return can_view_inventory(request.user)
        checker = None
        try:
            checker = getattr(view, "permission_map", {}).get(view.action)
        except Exception:
            checker = None
        if checker is None:
            checker = can_manage_catalog
        return checker(request.user)

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)

DEFAULT_ACTION_MAP = {
    # CRUD catálogo
    "create": can_manage_catalog,
    "update": can_manage_catalog,
    "partial_update": can_manage_catalog,
    "destroy": can_manage_catalog,

    # Movimientos de stock
    "confirm": can_move_stock,
    "cancel": can_move_stock,
    "complete": can_move_stock,

    # Conteos / ajustes
    "open": can_adjust_inventory,        # abrir conteo
    "add_line": can_adjust_inventory,    # agregar línea a conteo
    "close": can_adjust_inventory,       # cerrar conteo

    # Reservas
    "reserve": can_manage_reservations,
    "unreserve": can_manage_reservations,
    "fulfill": can_manage_reservations,
}


class InventoryAccessPermission(BasePermission):
    """
    Lectura: usuarios autenticados (can_view_inventory).
    Escritura: el checker se resuelve así:
      1) Si el ViewSet define `permission_map` (dict acción->checker), se usa.
      2) Si no, se usa DEFAULT_ACTION_MAP (arriba).
      3) Fallback: can_manage_catalog.
    """

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return can_view_inventory(request.user)

        # 1) ViewSet puede overridear con su propio mapa
        action = getattr(view, "action", None)
        checker = None
        try:
            checker = getattr(view, "permission_map", {}).get(action)
        except Exception:
            checker = None

        # 2) Si no hay checker propio, usamos el default
        if checker is None:
            checker = DEFAULT_ACTION_MAP.get(action, can_manage_catalog)

        return checker(request.user)

    def has_object_permission(self, request, view, obj):
        # Para este proyecto usamos la misma lógica a nivel de objeto.
        return self.has_permission(request, view)