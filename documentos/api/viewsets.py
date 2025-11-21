from __future__ import annotations

import csv
from io import StringIO

from django.http import FileResponse, Http404, HttpResponse
from django.utils.encoding import smart_str
from django.utils.timezone import localtime
from django.db import transaction
from django.db.models import Prefetch

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models.domain import (
    DocumentTemplate,
    Folder,
    Document,
    DocumentVersion,
    StorageAsset,
)
from .serializers import (
    DocumentTemplateReadSerializer,
    DocumentTemplateWriteSerializer,
    FolderReadSerializer,
    FolderWriteSerializer,
    DocumentReadSerializer,
    DocumentCreateSerializer,
    DocumentUpdateSerializer,
    DocumentRenderSerializer,
    DocumentMoveSerializer,
    DocumentAttachSerializer,
    DocumentVersionReadSerializer,
    StorageAssetReadSerializer,
)
from .filters import (
    TemplateFilter,
    FolderFilter,
    DocumentFilter,
    VersionFilter,
    AssetFilter,
)
from .throttles import ExportThrottle


# =========================
# Base con serializer por acción
# =========================
class SmartViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_action_classes: dict[str, type] = {}

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())


# =========================
# Templates
# =========================
class DocumentTemplateViewSet(SmartViewSet):
    queryset = DocumentTemplate.objects.all()
    filterset_class = TemplateFilter
    search_fields = ("slug", "name", "filename", "body")
    ordering_fields = ("slug", "name", "engine", "is_active", "created_at")
    ordering = ("slug",)

    serializer_class = DocumentTemplateReadSerializer
    serializer_action_classes = {
        "create": DocumentTemplateWriteSerializer,
        "update": DocumentTemplateWriteSerializer,
        "partial_update": DocumentTemplateWriteSerializer,
    }


# =========================
# Folders
# =========================
class FolderViewSet(SmartViewSet):
    queryset = Folder.objects.select_related("parent").all()
    filterset_class = FolderFilter
    search_fields = ("name", "slug", "path")
    ordering_fields = ("name", "slug", "path", "created_at")
    ordering = ("path",)

    serializer_class = FolderReadSerializer
    serializer_action_classes = {
        "create": FolderWriteSerializer,
        "update": FolderWriteSerializer,
        "partial_update": FolderWriteSerializer,
    }


# =========================
# Documents
# =========================
class DocumentViewSet(SmartViewSet):
    queryset = (
        Document.objects.select_related("template", "folder", "created_by")
        .prefetch_related(
            Prefetch("versions", queryset=DocumentVersion.objects.order_by("-number", "-created_at")),
        )
        .all()
    )
    filterset_class = DocumentFilter
    search_fields = ("title", "template__slug", "template__name", "folder__path")
    ordering_fields = ("created_at", "updated_at", "status", "title")
    ordering = ("-created_at",)

    serializer_class = DocumentReadSerializer
    serializer_action_classes = {
        "create": DocumentCreateSerializer,
        "update": DocumentUpdateSerializer,
        "partial_update": DocumentUpdateSerializer,
        "render": DocumentRenderSerializer,
        "move": DocumentMoveSerializer,
        "attach": DocumentAttachSerializer,
    }

    # --------- acciones de dominio ---------

    @action(detail=True, methods=["post"], url_path="render")
    @transaction.atomic
    def render(self, request, pk=None):
        """
        Renderiza el documento y (opcionalmente) crea snapshot de versión.
        """
        doc = self.get_object()
        s = DocumentRenderSerializer(
            data=request.data,
            context={"request": request, "document": doc},
        )
        s.is_valid(raise_exception=True)
        out = s.save()
        return Response({"ok": True, "document_id": doc.id, **out})

    @action(detail=True, methods=["post"], url_path="move")
    @transaction.atomic
    def move(self, request, pk=None):
        """
        Mueve el documento a otra carpeta.
        """
        doc = self.get_object()
        s = DocumentMoveSerializer(data=request.data, context={"document": doc})
        s.is_valid(raise_exception=True)
        out = s.save()
        return Response({"ok": True, **out})

    @action(detail=True, methods=["post"], url_path="attach")
    @transaction.atomic
    def attach(self, request, pk=None):
        """
        Adjunta/actualiza archivo binario del documento.
        """
        doc = self.get_object()
        s = DocumentAttachSerializer(
            data=request.data,
            context={"request": request, "document": doc},
        )
        s.is_valid(raise_exception=True)
        out = s.save()
        return Response({"ok": True, **out}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="versions")
    def versions(self, request, pk=None):
        """
        Lista de versiones del documento (más recientes primero).
        """
        doc = self.get_object()
        qs = doc.versions.order_by("-number", "-created_at")
        data = DocumentVersionReadSerializer(qs, many=True).data
        return Response(data)

    @action(detail=True, methods=["get"], url_path="download")
    def download(self, request, pk=None):
        """
        Descarga el archivo actual del documento.
        """
        doc = self.get_object()
        if not doc.file:
            raise Http404("Documento sin archivo.")
        resp = FileResponse(doc.file.open("rb"), as_attachment=True, filename=smart_str(doc.file.name))
        if doc.file_mime:
            resp["Content-Type"] = doc.file_mime
        return resp

    @action(
        detail=False,
        methods=["get"],
        url_path="export-csv",
        throttle_classes=[ExportThrottle],
    )
    def export_csv(self, request):
        """
        Exportación segura (sin context) de metadatos a CSV.
        """
        qs = self.filter_queryset(self.get_queryset())
        headers = [
            "id",
            "title",
            "template",
            "folder",
            "status",
            "file_mime",
            "file_size",
            "checksum",
            "created_by",
            "created_at",
            "updated_at",
        ]
        buffer = StringIO()
        w = csv.writer(buffer)
        w.writerow(headers)
        for d in qs.iterator():
            w.writerow(
                [
                    d.id,
                    d.title,
                    getattr(d.template, "slug", None),
                    getattr(d.folder, "path", None),
                    d.status,
                    d.file_mime or "",
                    d.file_size or 0,
                    d.checksum or "",
                    getattr(d.created_by, "username", ""),
                    localtime(d.created_at).isoformat() if d.created_at else "",
                    localtime(d.updated_at).isoformat() if d.updated_at else "",
                ]
            )
        data = "\ufeff" + buffer.getvalue()
        resp = HttpResponse(data, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="documentos.csv"'
        return resp


# =========================
# Versions (read-only)
# =========================
class DocumentVersionViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = DocumentVersion.objects.select_related("document", "created_by").all()
    filterset_class = VersionFilter
    search_fields = ("document__title", "checksum")
    ordering_fields = ("created_at", "number", "file_size")
    ordering = ("-created_at",)
    serializer_class = DocumentVersionReadSerializer

    @action(detail=True, methods=["get"], url_path="download")
    def download(self, request, pk=None):
        ver = self.get_object()
        if not ver.file:
            raise Http404("Versión sin archivo.")
        resp = FileResponse(ver.file.open("rb"), as_attachment=True, filename=smart_str(ver.file.name))
        if ver.file_mime:
            resp["Content-Type"] = ver.file_mime
        return resp


# =========================
# Assets (read-only)
# =========================
class StorageAssetViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = StorageAsset.objects.all()
    filterset_class = AssetFilter
    search_fields = ("name", "tag", "checksum")
    ordering_fields = ("created_at", "size")
    ordering = ("-created_at",)
    serializer_class = StorageAssetReadSerializer

    @action(detail=True, methods=["get"], url_path="download")
    def download(self, request, pk=None):
        asset = self.get_object()
        if not asset.file:
            raise Http404("Asset sin archivo.")
        resp = FileResponse(asset.file.open("rb"), as_attachment=True, filename=smart_str(asset.name or asset.file.name))
        if asset.mime:
            resp["Content-Type"] = asset.mime
        return resp
