from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .viewsets import (
    DocumentTemplateViewSet,
    FolderViewSet,
    DocumentViewSet,
    DocumentVersionViewSet,
    StorageAssetViewSet,
)

router = DefaultRouter()
router.register(r"templates", DocumentTemplateViewSet, basename="doc-templates")
router.register(r"folders", FolderViewSet, basename="doc-folders")
router.register(r"documents", DocumentViewSet, basename="documents")
router.register(r"versions", DocumentVersionViewSet, basename="doc-versions")
router.register(r"assets", StorageAssetViewSet, basename="doc-assets")

urlpatterns = [
    path("", include(router.urls)),
]
