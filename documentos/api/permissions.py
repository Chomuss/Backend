from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..policies import (
    can_manage_templates, can_view_document, can_edit_document,
    can_upload_asset, can_view_asset,
)

# Lectura/escritura básica autenticada
class IsAuthenticatedOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(getattr(request.user, "is_authenticated", False))
        return bool(getattr(request.user, "is_authenticated", False))

# Plantillas: sólo administradores
class CanManageTemplates(BasePermission):
    def has_permission(self, request, view):
        return can_manage_templates(request.user)

# Documentos: reglas por objeto
class DocumentObjectPermission(BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return can_view_document(request.user, obj)
        return can_edit_document(request.user, obj)

# Assets (storage)
class AssetPermission(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(getattr(request.user, "is_authenticated", False))
        return can_upload_asset(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return can_view_asset(request.user, obj)
        return can_upload_asset(request.user)
