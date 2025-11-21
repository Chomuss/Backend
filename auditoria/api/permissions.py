from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

from ..policies import can_view_audit, can_ingest_audit, can_delete_audit


class CanViewAudit(BasePermission):
    """
    Lectura de auditoría (lista/detalle).
    """
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return can_view_audit(request.user)
        return can_view_audit(request.user)

    def has_object_permission(self, request, view, obj):
        return can_view_audit(request.user)


class CanIngestAudit(BasePermission):
    """
    Crear eventos vía API (ingesta controlada).
    """
    def has_permission(self, request, view):
        return can_ingest_audit(request.user)

    def has_object_permission(self, request, view, obj):
        return can_ingest_audit(request.user)


class CanDeleteAudit(BasePermission):
    """
    Borrado/purga: altamente restringido.
    """
    def has_permission(self, request, view):
        return can_delete_audit(request.user)

    def has_object_permission(self, request, view, obj):
        return can_delete_audit(request.user)

class IsAuditorOrStaff(BasePermission):
    """
    Permite acceso a:
      - superuser / staff
      - usuarios en grupos 'auditores' / 'auditoria' / 'auditoría'
    """

    AUDIT_GROUPS = ("auditores", "auditoria", "auditoría")

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        if not user or not getattr(user, "is_authenticated", False):
            return False
        if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
            return True
        try:
            return user.groups.filter(name__in=self.AUDIT_GROUPS).exists()
        except Exception:
            return False

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)