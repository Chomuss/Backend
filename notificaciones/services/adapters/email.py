from __future__ import annotations

from .base import BaseAdapter, DeliveryResult
from ...models.domain import Notification


class EmailAdapter(BaseAdapter):
    channel = "EMAIL"

    def deliver(self, notif: Notification) -> DeliveryResult:
        """
        Simulación de envío de email. 
        """
        # Validación mínima
        if not notif.recipient or "@" not in notif.recipient:
            return self._sim_fail(code="422", body="Invalid recipient", category="VALIDATION")

        # Simulación
        message_id = f"email-local-{notif.id or 'new'}"
        return self._sim_ok(mid=message_id, code="202", body="QUEUED")
