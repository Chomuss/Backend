from __future__ import annotations

from rest_framework.throttling import SimpleRateThrottle

class _BaseObsThrottle(SimpleRateThrottle):
    """
    Base para throttles por usuario autenticado; si es anónimo, por IP.
    """
    scope = "obs_default"

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = f"user:{request.user.pk}"
        else:
            ident = self.get_ident(request)  # IP
        return self.cache_format % {"scope": self.scope, "ident": ident}


class AttachmentUploadThrottle(_BaseObsThrottle):
    """Más estricto: subida de adjuntos."""
    scope = "obs_attachment_upload"


class BulkThrottle(_BaseObsThrottle):
    """Para cargas/operaciones masivas (bulk)."""
    scope = "obs_bulk"


class ExportThrottle(_BaseObsThrottle):
    """Para endpoints de exportación."""
    scope = "obs_export"


class CommandThrottle(_BaseObsThrottle):
    """Acciones de estado: share, close, reopen, reassign, fulfill, complete, etc."""
    scope = "obs_command"


class ListReadThrottle(_BaseObsThrottle):
    """Listados de observaciones (si quieres limitar)."""
    scope = "obs_list"
