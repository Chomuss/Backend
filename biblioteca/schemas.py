from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiExample,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
)
from rest_framework import status

from .api.serializers import (
    BookReadSerializer,
    BookCopyReadSerializer,
    ReaderReadSerializer,
    PolicyReadSerializer,
    LoanReadSerializer,
    ReservationReadSerializer,
    FineTransactionReadSerializer,
    BookUpsertSerializer,
    BookCopyCreateSerializer,
    CopySetStatusSerializer,
    ReaderCreateSerializer,
    PolicyWriteSerializer,
    LoanCreateSerializer,
    LoanReturnSerializer,
    LoanRenewSerializer,
    ReservationCreateSerializer,
    ReservationCancelSerializer,
    ReservationFulfillSerializer,
    RecordPaymentSerializer,
)

# ---------------------------
# Parámetros comunes
# ---------------------------
PARAM_Q = OpenApiParameter("q", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Búsqueda textual (título, autor, etc.)")
PARAM_AUTHOR = OpenApiParameter("author", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtrar por author_id")
PARAM_CATEGORY = OpenApiParameter("category", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtrar por category_id")
PARAM_TAG = OpenApiParameter("tag", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Filtrar por category.slug")
PARAM_AVAILABLE = OpenApiParameter("available_only", OpenApiTypes.BOOL, OpenApiParameter.QUERY, description="Sólo con disponibilidad")

PARAM_BOOK = OpenApiParameter("book", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtrar por book_id")
PARAM_READER = OpenApiParameter("reader", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtrar por reader_id")
PARAM_STATUS = OpenApiParameter("status", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Estado de entidad")
PARAM_OVERDUE = OpenApiParameter("overdue", OpenApiTypes.BOOL, OpenApiParameter.QUERY, description="Sólo préstamos atrasados")


# ---------------------------
# Decorators para ViewSets
# ---------------------------
def schema_for_book_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar libros",
            parameters=[PARAM_Q, PARAM_AUTHOR, PARAM_CATEGORY, PARAM_TAG, PARAM_AVAILABLE],
            responses=BookReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle de libro", responses=BookReadSerializer),
        create=extend_schema(
            summary="Crear/actualizar libro (upsert por ISBN13)",
            request=BookUpsertSerializer,
            responses={status.HTTP_201_CREATED: BookReadSerializer},
            examples=[
                OpenApiExample(
                    "Ejemplo upsert libro",
                    value={
                        "isbn13": "9783161484100",
                        "title": "Introducción a la Programación",
                        "subtitle": "Una guía práctica",
                        "publisher_id": 1,
                        "published_year": 2024,
                        "author_ids": [2, 3],
                        "category_ids": [1, 5],
                        "cover_url": "https://…/cover.png",
                    },
                )
            ],
        ),
        partial_update=extend_schema(summary="Actualizar metadatos de libro", request=BookUpsertSerializer, responses=BookReadSerializer),
        destroy=extend_schema(summary="Eliminar libro (si procede)", responses={204: None}),
    )


def schema_for_copy_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar copias", responses=BookCopyReadSerializer),
        retrieve=extend_schema(summary="Detalle copia", responses=BookCopyReadSerializer),
        create=extend_schema(summary="Crear copia", request=BookCopyCreateSerializer, responses=BookCopyReadSerializer),
        destroy=extend_schema(summary="Eliminar copia", responses={204: None}),
    )


def schema_for_copy_actions():
    return {
        "set_status": extend_schema(
            summary="Cambiar estado de copia",
            request=CopySetStatusSerializer,
            responses=BookCopyReadSerializer,
        ),
    }


def schema_for_reader_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar lectores", responses=ReaderReadSerializer),
        retrieve=extend_schema(summary="Detalle lector", responses=ReaderReadSerializer),
        create=extend_schema(summary="Registrar lector", request=ReaderCreateSerializer, responses=ReaderReadSerializer),
        partial_update=extend_schema(summary="Actualizar lector", request=ReaderCreateSerializer, responses=ReaderReadSerializer),
        destroy=extend_schema(summary="Eliminar lector", responses={204: None}),
    )


def schema_for_policy_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar políticas", responses=PolicyReadSerializer),
        retrieve=extend_schema(summary="Detalle política", responses=PolicyReadSerializer),
        create=extend_schema(summary="Crear política", request=PolicyWriteSerializer, responses=PolicyReadSerializer),
        partial_update=extend_schema(summary="Actualizar política", request=PolicyWriteSerializer, responses=PolicyReadSerializer),
        destroy=extend_schema(summary="Eliminar política", responses={204: None}),
    )


def schema_for_loan_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar préstamos", parameters=[PARAM_STATUS, PARAM_READER, PARAM_BOOK, PARAM_OVERDUE], responses=LoanReadSerializer),
        retrieve=extend_schema(summary="Detalle préstamo", responses=LoanReadSerializer),
        create=extend_schema(summary="Crear préstamo", request=LoanCreateSerializer, responses=LoanReadSerializer),
        destroy=extend_schema(summary="Eliminar préstamo", responses={204: None}),
    )


def schema_for_loan_actions():
    return {
        "return_loan": extend_schema(summary="Registrar devolución", request=LoanReturnSerializer, responses={"type": "object"}),
        "renew_loan": extend_schema(summary="Renovar préstamo", request=LoanRenewSerializer, responses={"type": "object"}),
    }


def schema_for_reservation_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar reservas", parameters=[PARAM_STATUS, PARAM_READER, PARAM_BOOK], responses=ReservationReadSerializer),
        retrieve=extend_schema(summary="Detalle reserva", responses=ReservationReadSerializer),
        create=extend_schema(summary="Crear reserva", request=ReservationCreateSerializer, responses=ReservationReadSerializer),
        destroy=extend_schema(summary="Eliminar reserva", responses={204: None}),
    )


def schema_for_reservation_actions():
    return {
        "cancel": extend_schema(summary="Cancelar reserva", request=ReservationCancelSerializer, responses={"type": "object"}),
        "fulfill": extend_schema(summary="Cumplir reserva (entrega/loan)", request=ReservationFulfillSerializer, responses={"type": "object"}),
    }


def schema_for_fine_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar movimientos de multas", responses=FineTransactionReadSerializer),
        retrieve=extend_schema(summary="Detalle movimiento", responses=FineTransactionReadSerializer),
    )


def schema_for_fine_actions():
    return {
        "record_payment": extend_schema(summary="Registrar pago de multa", request=RecordPaymentSerializer, responses={"type": "object"}),
    }
