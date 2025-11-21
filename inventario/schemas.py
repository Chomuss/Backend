from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiExample,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
)

# ============================================
# Import seguro de serializers
# ============================================
def _try_import():
    try:
        from .api.serializers import (
            CategoryReadSerializer,
            CategoryWriteSerializer,
            ItemReadSerializer,
            ItemWriteSerializer,
            LocationReadSerializer,
            LocationWriteSerializer,
            StockMovementReadSerializer,
            StockMovementWriteSerializer,
            StockReservationReadSerializer,
            StockReservationWriteSerializer,
            StockCountReadSerializer,
            StockCountWriteSerializer,
        )
        return {
            "CatR": CategoryReadSerializer,
            "CatW": CategoryWriteSerializer,
            "ItemR": ItemReadSerializer,
            "ItemW": ItemWriteSerializer,
            "LocR": LocationReadSerializer,
            "LocW": LocationWriteSerializer,
            "MovR": StockMovementReadSerializer,
            "MovW": StockMovementWriteSerializer,
            "ResR": StockReservationReadSerializer,
            "ResW": StockReservationWriteSerializer,
            "CntR": StockCountReadSerializer,
            "CntW": StockCountWriteSerializer,
        }
    except Exception:
        return {
            "CatR": OpenApiTypes.OBJECT,
            "CatW": OpenApiTypes.OBJECT,
            "ItemR": OpenApiTypes.OBJECT,
            "ItemW": OpenApiTypes.OBJECT,
            "LocR": OpenApiTypes.OBJECT,
            "LocW": OpenApiTypes.OBJECT,
            "MovR": OpenApiTypes.OBJECT,
            "MovW": OpenApiTypes.OBJECT,
            "ResR": OpenApiTypes.OBJECT,
            "ResW": OpenApiTypes.OBJECT,
            "CntR": OpenApiTypes.OBJECT,
            "CntW": OpenApiTypes.OBJECT,
        }

S = _try_import()

# =========================
# Parámetros comunes
# =========================
PARAM_ITEM = OpenApiParameter("item", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtra por item_id")
PARAM_LOCATION = OpenApiParameter("location", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtra por location_id")
PARAM_STATUS = OpenApiParameter("status", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Estado (depende del recurso)")
PARAM_FROM = OpenApiParameter("from", OpenApiTypes.DATETIME, OpenApiParameter.QUERY, description="Desde fecha/hora (ISO-8601)")
PARAM_TO = OpenApiParameter("to", OpenApiTypes.DATETIME, OpenApiParameter.QUERY, description="Hasta fecha/hora (ISO-8601)")
PARAM_Q = OpenApiParameter("q", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Búsqueda fulltext simple")

# =========================
# Categorías
# =========================
def schema_for_category_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar categorías", parameters=[PARAM_Q], responses=S["CatR"]),
        retrieve=extend_schema(summary="Detalle categoría", responses=S["CatR"]),
        create=extend_schema(
            summary="Crear categoría",
            request=S["CatW"],
            responses=S["CatR"],
            examples=[
                OpenApiExample(
                    "Ejemplo",
                    value={"name": "Útiles escolares", "code": "SCHOOL_SUPPLIES", "is_active": True, "parent_id": None},
                )
            ],
        ),
        partial_update=extend_schema(summary="Actualizar categoría (PATCH)", request=S["CatW"], responses=S["CatR"]),
        destroy=extend_schema(summary="Eliminar categoría"),
    )

# =========================
# Ítems
# =========================
def schema_for_item_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar ítems", parameters=[PARAM_Q, PARAM_STATUS], responses=S["ItemR"]),
        retrieve=extend_schema(summary="Detalle ítem", responses=S["ItemR"]),
        create=extend_schema(
            summary="Crear ítem",
            request=S["ItemW"],
            responses=S["ItemR"],
            examples=[
                OpenApiExample(
                    "Ejemplo",
                    value={
                        "sku": "NB-100",
                        "name": "Cuaderno 100 hojas",
                        "uom": "UNIT",
                        "status": "ACTIVE",
                        "category_id": 3,
                        "reorder_point": "10.000",
                        "min_stock": "0.000",
                        "track_lot": False,
                        "track_expiry": False,
                        "default_location_id": None,
                    },
                )
            ],
        ),
        partial_update=extend_schema(summary="Actualizar ítem (PATCH)", request=S["ItemW"], responses=S["ItemR"]),
        destroy=extend_schema(summary="Eliminar ítem"),
    )

# =========================
# Ubicaciones
# =========================
def schema_for_location_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar ubicaciones", parameters=[PARAM_Q], responses=S["LocR"]),
        retrieve=extend_schema(summary="Detalle ubicación", responses=S["LocR"]),
        create=extend_schema(
            summary="Crear ubicación",
            request=S["LocW"],
            responses=S["LocR"],
            examples=[OpenApiExample("Ejemplo", value={"code": "BOD-PRINC", "name": "Bodega principal", "kind": "WAREHOUSE"})],
        ),
        partial_update=extend_schema(summary="Actualizar ubicación (PATCH)", request=S["LocW"], responses=S["LocR"]),
        destroy=extend_schema(summary="Eliminar ubicación"),
    )

# =========================
# Movimientos
# =========================
def schema_for_movement_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar movimientos de stock",
            parameters=[PARAM_ITEM, PARAM_LOCATION, PARAM_STATUS, PARAM_FROM, PARAM_TO],
            responses=S["MovR"],
        ),
        retrieve=extend_schema(summary="Detalle movimiento", responses=S["MovR"]),
        create=extend_schema(
            summary="Crear movimiento",
            request=S["MovW"],
            responses=S["MovR"],
            examples=[
                OpenApiExample(
                    "Ingreso por ajuste",
                    value={
                        "type": "ADJUSTMENT",
                        "item_id": 12,
                        "quantity": "25.000",
                        "from_location_id": None,
                        "to_location_id": 1,
                        "batch_code": "",
                        "reference": "CICLO-ENERO",
                        "note": "Ajuste inicial",
                    },
                ),
                OpenApiExample(
                    "Transferencia interna",
                    value={
                        "type": "INTERNAL",
                        "item_id": 12,
                        "quantity": "5.000",
                        "from_location_id": 1,
                        "to_location_id": 2,
                        "batch_code": "",
                        "reference": "MOVE#123",
                        "note": "Reposición de aula",
                    },
                ),
            ],
        ),
        partial_update=extend_schema(summary="Actualizar movimiento (PATCH)", request=S["MovW"], responses=S["MovR"]),
        destroy=extend_schema(summary="Eliminar movimiento"),
    )

# =========================
# Reservas
# =========================
def schema_for_reservation_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar reservas",
            parameters=[PARAM_ITEM, PARAM_LOCATION, PARAM_STATUS],
            responses=S["ResR"],
        ),
        retrieve=extend_schema(summary="Detalle reserva", responses=S["ResR"]),
        create=extend_schema(
            summary="Crear reserva",
            request=S["ResW"],
            responses=S["ResR"],
            examples=[
                OpenApiExample(
                    "Reserva para despacho",
                    value={"item_id": 9, "location_id": 1, "quantity": "3.000", "reference": "ORDER#12345", "expires_at": None},
                )
            ],
        ),
        partial_update=extend_schema(summary="Actualizar reserva (PATCH)", request=S["ResW"], responses=S["ResR"]),
        destroy=extend_schema(summary="Eliminar reserva"),
    )

# =========================
# Conteos
# =========================
def schema_for_count_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar conteos",
            parameters=[PARAM_LOCATION, PARAM_FROM, PARAM_TO],
            responses=S["CntR"],
        ),
        retrieve=extend_schema(summary="Detalle conteo", responses=S["CntR"]),
        create=extend_schema(
            summary="Abrir conteo",
            request=S["CntW"],
            responses=S["CntR"],
            examples=[
                OpenApiExample(
                    "Ejemplo",
                    value={"location_id": 1, "scheduled_at": None, "note": "Cierre mensual"},
                )
            ],
        ),
        partial_update=extend_schema(summary="Actualizar conteo (PATCH)", request=S["CntW"], responses=S["CntR"]),
        destroy=extend_schema(summary="Eliminar conteo"),
    )
