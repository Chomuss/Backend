from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
)

from .api.serializers import (
    SpaceReadSerializer,
    SpaceWriteSerializer,
    SpaceLayoutReadSerializer,
    SpaceLayoutWriteSerializer,
    SpaceLayoutSetDefaultSerializer,
    SpaceEquipmentReadSerializer,
    SpaceEquipmentWriteSerializer,
    BookingReadSerializer,
    BookingCreateSerializer,
    BookingUpdateSerializer,
    BookingConfirmSerializer,
    BookingCancelSerializer,
    BookingCompleteSerializer,
    SpaceClosureReadSerializer,
    SpaceClosureWriteSerializer,
    SpaceClosureCancelSerializer,
    OccupancyLogReadSerializer,
    OccupancyLogWriteSerializer,
)

# Parámetros comunes
PARAM_Q = OpenApiParameter("q", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Búsqueda simple")
PARAM_KIND = OpenApiParameter("kind", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Tipo de espacio")
PARAM_SPACE = OpenApiParameter("space", OpenApiTypes.INT, OpenApiParameter.QUERY, description="ID del espacio")
PARAM_STATUS = OpenApiParameter("status", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Estado de reserva")
PARAM_START = OpenApiParameter("start", OpenApiTypes.DATETIME, OpenApiParameter.QUERY, description="Inicio (>=)")
PARAM_END = OpenApiParameter("end", OpenApiTypes.DATETIME, OpenApiParameter.QUERY, description="Término (<=)")
PARAM_SOURCE = OpenApiParameter("source", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Fuente medición")


def schema_for_space_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar espacios",
            parameters=[PARAM_Q, PARAM_KIND],
            responses=SpaceReadSerializer,
        ),
        retrieve=extend_schema(
            summary="Detalle de espacio",
            responses=SpaceReadSerializer,
        ),
        create=extend_schema(
            summary="Crear espacio",
            request=SpaceWriteSerializer,
            responses=SpaceReadSerializer,
            examples=[
                OpenApiExample(
                    "Ejemplo",
                    value={"code": "A101", "name": "Sala A-101"},
                )
            ],
        ),
        partial_update=extend_schema(
            summary="Actualizar espacio (PATCH)",
            request=SpaceWriteSerializer,
            responses=SpaceReadSerializer,
        ),
        destroy=extend_schema(
            summary="Eliminar espacio",
        ),
    )


def schema_for_layout_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar layouts",
            responses=SpaceLayoutReadSerializer,
        ),
        retrieve=extend_schema(
            summary="Detalle layout",
            responses=SpaceLayoutReadSerializer,
        ),
        create=extend_schema(
            summary="Crear layout",
            request=SpaceLayoutWriteSerializer,
            responses=SpaceLayoutReadSerializer,
        ),
        partial_update=extend_schema(
            summary="Actualizar layout (PATCH)",
            request=SpaceLayoutWriteSerializer,
            responses=SpaceLayoutReadSerializer,
        ),
        destroy=extend_schema(
            summary="Eliminar layout",
        ),
        set_default=extend_schema(
            summary="Marcar como layout por defecto",
            request=SpaceLayoutSetDefaultSerializer,
            responses=SpaceLayoutReadSerializer,
        ),
    )


def schema_for_equipment_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar equipamiento",
            responses=SpaceEquipmentReadSerializer,
        ),
        retrieve=extend_schema(
            summary="Detalle equipamiento",
            responses=SpaceEquipmentReadSerializer,
        ),
        create=extend_schema(
            summary="Agregar equipamiento",
            request=SpaceEquipmentWriteSerializer,
            responses=SpaceEquipmentReadSerializer,
        ),
        partial_update=extend_schema(
            summary="Actualizar equipamiento (PATCH)",
            request=SpaceEquipmentWriteSerializer,
            responses=SpaceEquipmentReadSerializer,
        ),
        destroy=extend_schema(
            summary="Eliminar equipamiento",
        ),
    )


def schema_for_booking_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar reservas",
            parameters=[PARAM_SPACE, PARAM_STATUS, PARAM_START, PARAM_END],
            responses=BookingReadSerializer,
        ),
        retrieve=extend_schema(
            summary="Detalle reserva",
            responses=BookingReadSerializer,
        ),
        create=extend_schema(
            summary="Crear reserva",
            request=BookingCreateSerializer,
            responses=BookingReadSerializer,
        ),
        partial_update=extend_schema(
            summary="Actualizar reserva (PATCH)",
            request=BookingUpdateSerializer,
            responses=BookingReadSerializer,
        ),
        destroy=extend_schema(
            summary="Eliminar reserva (soft)",
        ),
        confirm=extend_schema(
            summary="Confirmar reserva",
            request=BookingConfirmSerializer,
            responses=BookingReadSerializer,
        ),
        cancel=extend_schema(
            summary="Cancelar reserva",
            request=BookingCancelSerializer,
            responses=BookingReadSerializer,
        ),
        complete=extend_schema(
            summary="Completar reserva",
            request=BookingCompleteSerializer,
            responses=BookingReadSerializer,
        ),
    )


def schema_for_closure_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar cierres",
            parameters=[PARAM_SPACE, PARAM_START, PARAM_END],
            responses=SpaceClosureReadSerializer,
        ),
        retrieve=extend_schema(
            summary="Detalle cierre",
            responses=SpaceClosureReadSerializer,
        ),
        create=extend_schema(
            summary="Crear cierre",
            request=SpaceClosureWriteSerializer,
            responses=SpaceClosureReadSerializer,
        ),
        destroy=extend_schema(
            summary="Eliminar cierre",
        ),
        cancel=extend_schema(
            summary="Cancelar (soft) cierre",
            request=SpaceClosureCancelSerializer,
            responses=SpaceClosureReadSerializer,
        ),
    )


def schema_for_occupancy_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar registros de ocupación",
            parameters=[PARAM_SPACE, PARAM_START, PARAM_END, PARAM_SOURCE],
            responses=OccupancyLogReadSerializer,
        ),
        retrieve=extend_schema(
            summary="Detalle de ocupación",
            responses=OccupancyLogReadSerializer,
        ),
        create=extend_schema(
            summary="Registrar ocupación",
            request=OccupancyLogWriteSerializer,
            responses=OccupancyLogReadSerializer,
        ),
        destroy=extend_schema(
            summary="Eliminar registro de ocupación",
        ),
    )
