from __future__ import annotations

from .base import BaseAdapter, DeliveryResult
from ...models.domain import Notification


class PushAdapter(BaseAdapter):
    channel = "PUSH"

    def deliver(self, notif: Notification) -> DeliveryResult:
        if not notif.recipient or len(notif.recipient) < 10:
            return self._sim_fail(code="422", body="Invalid token", category="VALIDATION")
        message_id = f"push-local-{notif.id or 'new'}"
        return self._sim_ok(mid=message_id, code="200", body="PUSHED")
