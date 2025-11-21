from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ...models.domain import Notification, ChannelEndpoint


@dataclass
class DeliveryResult:
    ok: bool
    provider_message_id: str = ""
    response_code: str = ""
    response_body: str = ""
    error_category: str = ""
    detail: str = ""


class Adapter(Protocol):
    """
    Interface de envío. Cada adaptador debe implementar deliver().
    """
    def __init__(self, endpoint: ChannelEndpoint): ... 

    def deliver(self, notif: Notification) -> DeliveryResult: ...  


class BaseAdapter:
    """
    Base sin dependencias de terceros. Los adaptadores concretos heredan de esta clase.
    """
    channel: str = "GENERIC"
    provider: str = "LOCAL"

    def __init__(self, endpoint: ChannelEndpoint):
        self.endpoint = endpoint

    # “Simula” el envío con éxito.
    def _sim_ok(self, *, mid: str = "local-msg-1", code: str = "200", body: str = "OK") -> DeliveryResult:
        return DeliveryResult(ok=True, provider_message_id=mid, response_code=code, response_body=body)

    def _sim_fail(self, *, code: str = "500", body: str = "ERROR", category: str = "GENERIC", detail: str = "") -> DeliveryResult:
        return DeliveryResult(ok=False, response_code=code, response_body=body, error_category=category, detail=detail)
