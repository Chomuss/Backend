from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
)

from .api.serializers import (
    DeviceReadSerializer,
    DeviceWriteSerializer,
    PreferenceReadSerializer,
    PreferenceWriteSerializer,
    ShortcutReadSerializer,
    ShortcutWriteSerializer,
    FeedItemReadSerializer,
)

# =========================
# Parámetros comunes
# =========================
PARAM_Q = OpenApiParameter(
    "q",
    OpenApiTypes.STR,
    OpenApiParameter.QUERY,
    description="Búsqueda por texto",
)

PARAM_PLATFORM = OpenApiParameter(
    "platform",
    OpenApiTypes.STR,
    OpenApiParameter.QUERY,
    description="Plataforma (ANDROID/IOS)",
)

PARAM_STATUS = OpenApiParameter(
    "status",
    OpenApiTypes.STR,
    OpenApiParameter.QUERY,
    description="Estado del dispositivo",
)

PARAM_INCLUDE_DISMISSED = OpenApiParameter(
    "include_dismissed",
    OpenApiTypes.BOOL,
    OpenApiParameter.QUERY,
    description="Incluir descartados en el feed",
)

PARAM_LIMIT = OpenApiParameter(
    "limit",
    OpenApiTypes.INT,
    OpenApiParameter.QUERY,
    description="Límite de elementos",
)

# =========================
# Devices
# =========================
def schema_for_device_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar dispositivos",
            parameters=[PARAM_Q, PARAM_PLATFORM, PARAM_STATUS],
            responses=DeviceReadSerializer,
        ),
        retrieve=extend_schema(
            summary="Detalle de dispositivo",
            responses=DeviceReadSerializer,
        ),
        create=extend_schema(
            summary="Registrar/actualizar dispositivo",
            request=DeviceWriteSerializer,
            responses=DeviceReadSerializer,
            examples=[
                OpenApiExample(
                    "Registro simple",
                    value={
                        "platform": "ANDROID",
                        "device_uid": "abcd-1234",
                        "app_version": "1.2.3",
                        "push_token": "fcm_XXXX",
                    },
                )
            ],
        ),
        partial_update=extend_schema(
            summary="Actualizar dispositivo (PATCH)",
            request=DeviceWriteSerializer,
            responses=DeviceReadSerializer,
        ),
        destroy=extend_schema(
            summary="Eliminar (soft) dispositivo",
        ),
    )


def schema_for_device_actions():
    return {
        "heartbeat": extend_schema(
            summary="Heartbeat del dispositivo",
            request=OpenApiTypes.OBJECT,
            responses=DeviceReadSerializer,
            examples=[
                OpenApiExample(
                    "Ping",
                    value={"device_uid": "abcd-1234", "app_version": "1.2.4"},
                )
            ],
        ),
        "set_status": extend_schema(
            summary="Cambiar estado del dispositivo",
            request=OpenApiTypes.OBJECT,
            responses=DeviceReadSerializer,
            examples=[
                OpenApiExample(
                    "Bloquear",
                    value={"status": "BLOCKED"},
                )
            ],
        ),
        "check_update": extend_schema(
            summary="Verificar actualización disponible",
            parameters=[
                OpenApiParameter(
                    "platform",
                    OpenApiTypes.STR,
                    OpenApiParameter.QUERY,
                ),
                OpenApiParameter(
                    "package_id",
                    OpenApiTypes.STR,
                    OpenApiParameter.QUERY,
                ),
                OpenApiParameter(
                    "client_version",
                    OpenApiTypes.STR,
                    OpenApiParameter.QUERY,
                ),
            ],
            responses=OpenApiTypes.OBJECT,
        ),
    }


# =========================
# Preferences
# =========================
def schema_for_preference_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar mis preferencias",
            responses=PreferenceReadSerializer,
        ),
        create=extend_schema(
            summary="Definir/actualizar preferencia",
            request=PreferenceWriteSerializer,
            responses=PreferenceReadSerializer,
            examples=[
                OpenApiExample(
                    "Ejemplo",
                    value={"key": "ui.theme", "value": "dark", "scope": "USER"},
                )
            ],
        ),
        destroy=extend_schema(
            summary="Eliminar preferencia",
        ),
    )


def schema_for_preference_actions():
    return {
        "bulk": extend_schema(
            summary="Actualizar preferencias en bloque",
            request=OpenApiTypes.OBJECT,
            responses=OpenApiTypes.OBJECT,
            examples=[
                OpenApiExample(
                    "Payload",
                    value={
                        "scope": "USER",
                        "payload": {
                            "ui.theme": "dark",
                            "home.showTips": False,
                        },
                    },
                )
            ],
        )
    }


# =========================
# Shortcuts
# =========================
def schema_for_shortcut_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar shortcuts",
            responses=ShortcutReadSerializer,
        ),
        create=extend_schema(
            summary="Crear shortcut",
            request=ShortcutWriteSerializer,
            responses=ShortcutReadSerializer,
            examples=[
                OpenApiExample(
                    "Ejemplo",
                    value={
                        "label": "Mis clases",
                        "icon": "calendar",
                        "url": "/app/classes",
                        "position": 1,
                    },
                )
            ],
        ),
        partial_update=extend_schema(
            summary="Actualizar shortcut (PATCH)",
            request=ShortcutWriteSerializer,
            responses=ShortcutReadSerializer,
        ),
        destroy=extend_schema(
            summary="Eliminar shortcut",
        ),
    )


# =========================
# Feed
# =========================
def schema_for_feed_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar feed",
            parameters=[PARAM_INCLUDE_DISMISSED, PARAM_LIMIT],
            responses=FeedItemReadSerializer,
        )
    )


def schema_for_feed_actions():
    return {
        "mark_read": extend_schema(
            summary="Marcar feed como leído",
            request=OpenApiTypes.OBJECT,
            responses=OpenApiTypes.OBJECT,
            examples=[
                OpenApiExample(
                    "Ejemplo",
                    value={"feed_item_id": 101},
                )
            ],
        ),
        "dismiss": extend_schema(
            summary="Descartar entrada del feed",
            request=OpenApiTypes.OBJECT,
            responses=OpenApiTypes.OBJECT,
        ),
        "pin": extend_schema(
            summary="Fijar/Desfijar entrada del feed",
            request=OpenApiTypes.OBJECT,
            responses=OpenApiTypes.OBJECT,
            examples=[
                OpenApiExample(
                    "Fijar",
                    value={"feed_item_id": 101, "pinned": True},
                )
            ],
        ),
    }
