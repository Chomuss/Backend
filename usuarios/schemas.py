from __future__ import annotations

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers


# =========================
# Respuestas estándar 
# =========================
OkEnvelope = inline_serializer(
    name="OkEnvelope",
    fields={
        "ok": serializers.BooleanField(default=True),
        "data": serializers.JSONField(required=False),
        "detail": serializers.CharField(required=False),
    },
)

ErrorEnvelope = inline_serializer(
    name="ErrorEnvelope",
    fields={
        "ok": serializers.BooleanField(default=False),
        "detail": serializers.CharField(),
    },
)

OkResponse = OpenApiResponse(response=OkEnvelope, description="Respuesta exitosa")
ErrorResponse = OpenApiResponse(response=ErrorEnvelope, description="Error de validación o negocio")


# =========================
# Parámetros comunes de listado/búsqueda
# =========================
PARAM_Q = OpenApiParameter("q", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Búsqueda general.")
PARAM_LIMIT = OpenApiParameter("limit", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Límite de resultados (sugerencias).")
PARAM_ORDERING = OpenApiParameter("ordering", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Campos de ordenamiento CSV.")
PARAM_GROUP = OpenApiParameter("group", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Filtrar por 1 grupo (nombre).")
PARAM_GROUPS = OpenApiParameter("groups", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Filtrar por grupos (nombres CSV).")
PARAM_EMAIL_EXISTS = OpenApiParameter("email_exists", OpenApiTypes.BOOL, OpenApiParameter.QUERY, description="Solo con/sin email.")
PARAM_STATUS_IN = OpenApiParameter("status_in", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Estados CSV.")
PARAM_DATE_JOINED_FROM = OpenApiParameter("date_joined_from", OpenApiTypes.DATETIME, OpenApiParameter.QUERY)
PARAM_DATE_JOINED_TO = OpenApiParameter("date_joined_to", OpenApiTypes.DATETIME, OpenApiParameter.QUERY)
PARAM_LAST_LOGIN_FROM = OpenApiParameter("last_login_from", OpenApiTypes.DATETIME, OpenApiParameter.QUERY)
PARAM_LAST_LOGIN_TO = OpenApiParameter("last_login_to", OpenApiTypes.DATETIME, OpenApiParameter.QUERY)


# =========================
# Ejemplos reutilizables
# =========================
EXAMPLE_OK = OpenApiExample(
    "OK básico",
    value={"ok": True, "data": {"id": 1}},
)

EXAMPLE_ERR = OpenApiExample(
    "Error básico",
    value={"ok": False, "detail": "Mensaje de error"},
    response_only=True,
)


# =========================
# Decoradores de vistas
# =========================
def schema_user_list(item_serializer: serializers.SerializerMetaclass):
    return extend_schema(
        parameters=[
            PARAM_Q, PARAM_ORDERING,
            PARAM_GROUP, PARAM_GROUPS,
            PARAM_EMAIL_EXISTS, PARAM_STATUS_IN,
            PARAM_DATE_JOINED_FROM, PARAM_DATE_JOINED_TO,
            PARAM_LAST_LOGIN_FROM, PARAM_LAST_LOGIN_TO,
        ],
        responses={
            200: OpenApiResponse(
                response=inline_serializer(
                    name="UserListResponse",
                    fields={
                        "ok": serializers.BooleanField(default=True),
                        "data": item_serializer(many=True),
                    },
                ),
                description="Listado de usuarios",
            ),
            400: ErrorResponse,
        },
        examples=[EXAMPLE_OK, EXAMPLE_ERR],
    )


def schema_user_read(item_serializer: serializers.SerializerMetaclass):
    return extend_schema(
        responses={200: OkResponse, 404: ErrorResponse},
        examples=[EXAMPLE_OK, EXAMPLE_ERR],
    )


def schema_user_write(request_serializer: serializers.SerializerMetaclass, response_serializer: serializers.SerializerMetaclass):
    return extend_schema(
        request=request_serializer,
        responses={
            200: OpenApiResponse(
                response=inline_serializer(
                    name="UserWriteOk",
                    fields={"ok": serializers.BooleanField(default=True), "data": response_serializer()},
                )
            ),
            201: OpenApiResponse(
                response=inline_serializer(
                    name="UserCreateOk",
                    fields={"ok": serializers.BooleanField(default=True), "data": response_serializer()},
                )
            ),
            400: ErrorResponse,
        },
        examples=[EXAMPLE_OK, EXAMPLE_ERR],
    )


def schema_simple_ok(description: str = "OK"):
    return extend_schema(
        responses={200: OkResponse, 400: ErrorResponse},
        examples=[EXAMPLE_OK, EXAMPLE_ERR],
        description=description,
    )


def schema_suggest():
    return extend_schema(
        parameters=[PARAM_Q, PARAM_LIMIT],
        responses={200: OkResponse},
        examples=[OpenApiExample("Sugerencias", value={
            "ok": True,
            "data": [{"id": 10, "label": "Ana Pérez", "username": "aperez", "avatar_url": None}],
        })],
    )


def schema_bulk_ok():
    return extend_schema(
        request=inline_serializer(
            name="BulkIdsPayload",
            fields={
                "ids": serializers.ListField(child=serializers.IntegerField()),
                "group_names": serializers.ListField(child=serializers.CharField(), required=False),
                "account_status": serializers.CharField(required=False),
            },
        ),
        responses={200: OkResponse, 400: ErrorResponse},
    )


# =========================
# Export
# =========================
__all__ = [
    "OkEnvelope",
    "ErrorEnvelope",
    "OkResponse",
    "ErrorResponse",
    "PARAM_Q",
    "PARAM_LIMIT",
    "PARAM_ORDERING",
    "PARAM_GROUP",
    "PARAM_GROUPS",
    "PARAM_EMAIL_EXISTS",
    "PARAM_STATUS_IN",
    "PARAM_DATE_JOINED_FROM",
    "PARAM_DATE_JOINED_TO",
    "PARAM_LAST_LOGIN_FROM",
    "PARAM_LAST_LOGIN_TO",
    "EXAMPLE_OK",
    "EXAMPLE_ERR",
    "schema_user_list",
    "schema_user_read",
    "schema_user_write",
    "schema_simple_ok",
    "schema_suggest",
    "schema_bulk_ok",
]
