# apps/core/schemas.py
from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiParameter, OpenApiTypes, OpenApiExample,
    extend_schema, extend_schema_view
)
from rest_framework import status
from .api.serializers import (
    LockReadSerializer,
    LockAcquireSerializer,
    LockRefreshSerializer,
    LockReleaseSerializer,
)
# -------------------------
# Health endpoint
# -------------------------
def schema_for_health_endpoint():
    return extend_schema(
        summary="Healthcheck de Core",
        description="Verifica DB, cache, migraciones, settings claves, mantenimiento activo, tokens y locks.",
        responses={
            status.HTTP_200_OK: {
                "type": "object",
                "properties": {
                    "ok": {"type": "boolean"},
                    "warnings": {"type": "array", "items": {"type": "string"}},
                    "details": {"type": "object"},
                    "timestamp": {"type": "string"},
                    "host": {"type": "string"},
                },
            }
        },
        examples=[
            OpenApiExample(
                "Ejemplo OK",
                value={
                    "ok": True,
                    "warnings": [],
                    "details": {
                        "db": {"ok": True},
                        "cache": {"ok": True},
                        "migrations": {"ok": True, "pending": False},
                        "settings": {"ok": True, "missing": []},
                        "maintenance": {"ok": True, "active": []},
                        "tokens": {"ok": True, "expired_active": 0},
                        "locks": {"ok": True, "stale": 0},
                        "flags": {"ok": True, "enabled_out_of_window": 0},
                    },
                    "timestamp": "2025-10-01T10:15:00Z",
                    "host": "app-1",
                },
            )
        ],
    )


# -------------------------
# FeatureFlags ViewSet
# -------------------------
PARAM_ENV = OpenApiParameter("environment", OpenApiTypes.STR, OpenApiParameter.QUERY, description="prod|stage|test|dev")
PARAM_ENABLED = OpenApiParameter("is_enabled", OpenApiTypes.BOOL, OpenApiParameter.QUERY, description="Filtrar por habilitado")
PARAM_Q = OpenApiParameter("q", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Búsqueda por slug|name")

def schema_for_featureflag_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar FeatureFlags",
            parameters=[PARAM_ENV, PARAM_ENABLED, PARAM_Q],
            responses={
                status.HTTP_200_OK: {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "slug": {"type": "string"},
                            "name": {"type": "string"},
                            "description": {"type": "string"},
                            "environment": {"type": "string"},
                            "is_enabled": {"type": "boolean"},
                            "rollout_percentage": {"type": "integer"},
                            "conditions": {"type": "object"},
                            "starts_at": {"type": "string", "nullable": True},
                            "ends_at": {"type": "string", "nullable": True},
                            "updated_at": {"type": "string", "nullable": True},
                        },
                    },
                }
            },
        ),
        retrieve=extend_schema(summary="Detalle FeatureFlag"),
        create=extend_schema(
            summary="Crear FeatureFlag",
            responses={status.HTTP_201_CREATED: {"type": "object"}},
        ),
        partial_update=extend_schema(summary="Actualizar FeatureFlag"),
        destroy=extend_schema(summary="Eliminar FeatureFlag"),
    )


# -------------------------
# SystemSettings ViewSet
# -------------------------
PARAM_TYPE = OpenApiParameter("type", OpenApiTypes.STR, OpenApiParameter.QUERY, description="STRING|INT|BOOL|JSON|LIST|URL|EMAIL|SECRET")
def schema_for_setting_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar SystemSettings",
            parameters=[PARAM_TYPE, PARAM_Q],
            responses={"type": "array", "items": {"type": "object"}},
        ),
        retrieve=extend_schema(summary="Detalle SystemSetting"),
        create=extend_schema(summary="Crear SystemSetting"),
        partial_update=extend_schema(summary="Actualizar SystemSetting"),
        destroy=extend_schema(summary="Eliminar SystemSetting (soft)"),
    )


# -------------------------
# Banners y Maintenance
# -------------------------
def schema_for_banner_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar banners"),
        retrieve=extend_schema(summary="Detalle banner"),
        create=extend_schema(summary="Crear banner"),
        partial_update=extend_schema(summary="Actualizar banner"),
        destroy=extend_schema(summary="Eliminar banner (soft)"),
    )

def schema_for_maintenance_viewset():
    return extend_schema_view(
        list=extend_schema(summary="Listar ventanas de mantenimiento"),
        retrieve=extend_schema(summary="Detalle ventana"),
        create=extend_schema(summary="Crear ventana"),
        partial_update=extend_schema(summary="Actualizar ventana"),
        destroy=extend_schema(summary="Eliminar ventana (soft)"),
    )

def schema_for_lock_viewset():
    """
    Documenta CoreLockViewSet:
      - list/retrieve
      - acquire (POST /locks/acquire)
      - refresh (POST /locks/{id}/refresh)
      - release (POST /locks/{id}/release)
    """
    return extend_schema_view(
        list=extend_schema(
            summary="Listar locks activos",
            responses=LockReadSerializer,
        ),
        retrieve=extend_schema(
            summary="Detalle de un lock",
            responses=LockReadSerializer,
        ),
        acquire=extend_schema(
            summary="Adquirir un lock",
            request=LockAcquireSerializer,
            responses={
                status.HTTP_200_OK: {
                    "type": "object",
                    "properties": {
                        "ok": {"type": "boolean"},
                        "detail": {"type": "string"},
                    },
                    "required": ["ok"],
                }
            },
            examples=[
                OpenApiExample(
                    "Adquirido",
                    value={"ok": True, "detail": "Lock adquirido."},
                ),
                OpenApiExample(
                    "En uso",
                    value={"ok": False, "detail": "Lock en uso."},
                ),
            ],
        ),
        refresh=extend_schema(
            summary="Refrescar TTL de un lock",
            request=LockRefreshSerializer,
            responses={
                status.HTTP_200_OK: {
                    "type": "object",
                    "properties": {"ok": {"type": "boolean"}},
                    "required": ["ok"],
                }
            },
        ),
        release=extend_schema(
            summary="Liberar un lock",
            request=LockReleaseSerializer,
            responses={
                status.HTTP_200_OK: {
                    "type": "object",
                    "properties": {"ok": {"type": "boolean"}},
                    "required": ["ok"],
                }
            },
        ),
    )