from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from ..api.viewsets import (
    ContactViewSet,
    MessageTemplateViewSet,
    BroadcastCampaignViewSet,
    OutboxMessageViewSet,
)


router = DefaultRouter()
router.register(r"contacts", ContactViewSet, basename="msg-contacts")
router.register(r"templates", MessageTemplateViewSet, basename="msg-templates")
router.register(r"campaigns", BroadcastCampaignViewSet, basename="msg-campaigns")
router.register(r"outbox", OutboxMessageViewSet, basename="msg-outbox")

urlpatterns = [
    path("", include(router.urls)),
]
