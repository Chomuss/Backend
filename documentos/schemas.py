from __future__ import annotations

from drf_spectacular.utils import (
    extend_schema, extend_schema_view, OpenApiExample, OpenApiParameter, OpenApiTypes
)
from rest_framework import status

from .api.serializers import (
    # Templates
    DocumentTemplateReadSerializer, DocumentTemplateWriteSerializer,
    # Folders
    FolderReadSerializer, FolderWriteSerializer,
    # Documents
    DocumentReadSerializer, DocumentCreateSerializer, DocumentUpdateSerializer, DocumentRenderSerializer,
    DocumentVersionReadSerializer,
    # Assets
    StorageAssetReadSerializer, StorageAssetUploadSerializer,
)

# Parámetros comunes
PARAM_Q = OpenApiParameter("q", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Búsqueda libre")
PARAM_TEMPLATE = OpenApiParameter("template", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtrar por template_id")
PARAM_FOLDER = OpenApiParameter("folder", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtrar por folder_id")
PARAM_AUTHOR = OpenApiParameter("author", OpenApiTypes.INT, OpenApiParameter.QUERY, description="Filtrar por author_id")
PARAM_STATUS = OpenApiParameter("status", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Estado del documento")
PARAM_CREATED = OpenApiParameter("created_after", OpenApiTypes.DATETIME, OpenApiParameter.QUERY)
PARAM_CREATED_TO = OpenApiParameter("created_before", OpenApiTypes.DATETIME, OpenApiParameter.QUERY)


# ----------------------------
# TEMPLATES
# ----------------------------
def schema_for_template_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar plantillas",
            parameters=[OpenApiParameter("engine", OpenApiTypes.STR, OpenApiParameter.QUERY), PARAM_Q],
            responses=DocumentTemplateReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle plantilla", responses=DocumentTemplateReadSerializer),
        create=extend_schema(
            summary="Crear plantilla",
            request=DocumentTemplateWriteSerializer,
            responses={status.HTTP_201_CREATED: DocumentTemplateReadSerializer},
            examples=[
                OpenApiExample(
                    "Plantilla básica (motor DJANGO)",
                    value={
                        "slug": "cert-alumno",
                        "name": "Certificado Alumno Regular",
                        "engine": "DJANGO",
                        "output_mime": "text/html",
                        "filename": "certificado.html",
                        "body": "<h1>{{ alumno }}</h1><p>Curso: {{ curso }}</p>",
                    },
                )
            ],
        ),
        partial_update=extend_schema(
            summary="Actualizar parcialmente plantilla",
            request=DocumentTemplateWriteSerializer,
            responses=DocumentTemplateReadSerializer,
        ),
        destroy=extend_schema(summary="Eliminar plantilla"),
    )


# ----------------------------
# FOLDERS
# ----------------------------
def schema_for_folder_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar carpetas",
            parameters=[PARAM_Q, OpenApiParameter("parent", OpenApiTypes.INT, OpenApiParameter.QUERY)],
            responses=FolderReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle carpeta", responses=FolderReadSerializer),
        create=extend_schema(summary="Crear carpeta", request=FolderWriteSerializer, responses=FolderReadSerializer),
        partial_update=extend_schema(summary="Actualizar carpeta", request=FolderWriteSerializer, responses=FolderReadSerializer),
        destroy=extend_schema(summary="Eliminar carpeta"),
    )


# ----------------------------
# DOCUMENTS
# ----------------------------
def schema_for_document_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar documentos",
            parameters=[PARAM_Q, PARAM_TEMPLATE, PARAM_FOLDER, PARAM_AUTHOR, PARAM_STATUS, PARAM_CREATED, PARAM_CREATED_TO],
            responses=DocumentReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle documento", responses=DocumentReadSerializer),
        create=extend_schema(
            summary="Crear documento",
            request=DocumentCreateSerializer,
            responses={status.HTTP_201_CREATED: DocumentReadSerializer},
            examples=[
                OpenApiExample(
                    "Creación desde plantilla",
                    value={
                        "title": "Certificado Juan Pérez",
                        "template_id": 1,
                        "context": {"alumno": "Juan Pérez", "curso": "3°B"},
                        "folder_id": None,
                    },
                )
            ],
        ),
        partial_update=extend_schema(
            summary="Actualizar documento (PATCH)",
            request=DocumentUpdateSerializer,
            responses=DocumentReadSerializer,
        ),
        destroy=extend_schema(summary="Eliminar documento"),
    )


def schema_for_document_actions():
    return {
        "render": extend_schema(
            summary="Renderizar documento",
            request=DocumentRenderSerializer,
            responses={status.HTTP_200_OK: DocumentReadSerializer},
        ),
        "download": extend_schema(
            summary="Descargar archivo del documento",
            responses={status.HTTP_200_OK: {"content": {"*/*": {}}}},
        ),
        "list_versions": extend_schema(
            summary="Listar versiones",
            responses=DocumentVersionReadSerializer,
        ),
    }


# ----------------------------
# VERSIONS
# ----------------------------
def schema_for_version_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar versiones",
            parameters=[OpenApiParameter("document", OpenApiTypes.INT, OpenApiParameter.QUERY)],
            responses=DocumentVersionReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle versión", responses=DocumentVersionReadSerializer),
        destroy=extend_schema(summary="Eliminar versión"),
    )


# ----------------------------
# ASSETS
# ----------------------------
def schema_for_asset_viewset():
    return extend_schema_view(
        list=extend_schema(
            summary="Listar activos",
            parameters=[PARAM_Q, OpenApiParameter("tag", OpenApiTypes.STR, OpenApiParameter.QUERY)],
            responses=StorageAssetReadSerializer,
        ),
        retrieve=extend_schema(summary="Detalle activo", responses=StorageAssetReadSerializer),
        create=extend_schema(
            summary="Subir activo",
            request=StorageAssetUploadSerializer,
            responses={status.HTTP_201_CREATED: StorageAssetReadSerializer},
        ),
        destroy=extend_schema(summary="Eliminar activo"),
    )
