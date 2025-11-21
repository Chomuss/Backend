from __future__ import annotations

from rest_framework.throttling import UserRateThrottle


class NotifBurstThrottle(UserRateThrottle):
    """
    Limita acciones rápidas (ej. send-now) para evitar spam accidental.
    """
    scope = "notif_burst" 


class NotifSustainedThrottle(UserRateThrottle):
    """
    Limita sostenido (colas/envíos programados).
    """
    scope = "notif_sustained" 


class ExportThrottle(UserRateThrottle):
    """
    Para exportaciones de registros de intentos/notificaciones.
    """
    scope = "notif_export"
