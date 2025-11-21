from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiParameter, OpenApiExample, OpenApiTypes, extend_schema, extend_schema_view
)
from rest_framework import status

PARAM_PERIOD = OpenApiParameter("period", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtra por período (ID)")
PARAM_DOW = OpenApiParameter("day_of_week", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Día de la semana 1..7 (Lunes=1)")
PARAM_BLOCK = OpenApiParameter("block", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtra por bloque (ID)")
PARAM_TEACHER = OpenApiParameter("teacher", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtra por docente_id")
PARAM_ROOM = OpenApiParameter("room", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtra por sala_id")
PARAM_CS = OpenApiParameter("course_subject", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtra por course_subject_id")


def schema_for_timetable_entry_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar entradas de horario",
            parameters=[PARAM_PERIOD, PARAM_DOW, PARAM_BLOCK, PARAM_TEACHER, PARAM_ROOM, PARAM_CS],
            responses=OpenApiTypes.OBJECT,
        ),
        retrieve=extend_schema(summary="Detalle de entrada", responses=OpenApiTypes.OBJECT),
        create=extend_schema(
            summary="Crear entrada de horario",
            request=OpenApiTypes.OBJECT,
            responses={status.HTTP_201_CREATED: OpenApiTypes.OBJECT},
            examples=[
                OpenApiExample(
                    "Ejemplo creación",
                    value={
                        "period": 2025,
                        "day_of_week": 3,
                        "block": 12,
                        "course_subject": 345,
                        "teacher": 78,
                        "room": 9,
                        "notes": "Laboratorio"
                    },
                )
            ],
        ),
        partial_update=extend_schema(summary="Actualizar entrada (PATCH)", request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT),
        destroy=extend_schema(summary="Eliminar entrada", responses={204: None}),
    )


def schema_for_block_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar bloques", responses=OpenApiTypes.OBJECT),
        retrieve=extend_schema(summary="Detalle bloque", responses=OpenApiTypes.OBJECT),
        create=extend_schema(
            summary="Crear bloque",
            request=OpenApiTypes.OBJECT,
            responses={status.HTTP_201_CREATED: OpenApiTypes.OBJECT},
            examples=[OpenApiExample("Ejemplo", value={"code": "B3", "start_time": "10:15", "end_time": "11:00"})],
        ),
        partial_update=extend_schema(summary="Actualizar bloque (PATCH)", request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT),
        destroy=extend_schema(summary="Eliminar bloque", responses={204: None}),
    )


def schema_for_room_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar salas", responses=OpenApiTypes.OBJECT),
        retrieve=extend_schema(summary="Detalle sala", responses=OpenApiTypes.OBJECT),
        create=extend_schema(
            summary="Crear sala",
            request=OpenApiTypes.OBJECT,
            responses={status.HTTP_201_CREATED: OpenApiTypes.OBJECT},
            examples=[OpenApiExample("Ejemplo", value={"code": "LAB-02", "name": "Laboratorio 2", "capacity": 30})],
        ),
        partial_update=extend_schema(summary="Actualizar sala (PATCH)", request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT),
        destroy=extend_schema(summary="Eliminar sala", responses={204: None}),
    )


def schema_for_exception_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar excepciones de horario",
            parameters=[OpenApiParameter("date", OpenApiTypes.DATE, OpenApiParameter.QUERY, description="YYYY-MM-DD")],
            responses=OpenApiTypes.OBJECT,
        ),
        retrieve=extend_schema(summary="Detalle excepción", responses=OpenApiTypes.OBJECT),
        create=extend_schema(
            summary="Crear excepción",
            request=OpenApiTypes.OBJECT,
            responses={status.HTTP_201_CREATED: OpenApiTypes.OBJECT},
            examples=[
                OpenApiExample(
                    "Ejemplo",
                    value={
                        "timetable": 123,
                        "date": "2025-05-14",
                        "action": "ROOM",
                        "new_room": 9,
                        "notes": "Cambio por mantenimiento"
                    },
                )
            ],
        ),
        partial_update=extend_schema(summary="Actualizar excepción (PATCH)", request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT),
        destroy=extend_schema(summary="Eliminar excepción", responses={204: None}),
    )
