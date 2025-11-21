from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from ..api.viewsets import (
    NotificationTemplateViewSet,
    TopicViewSet,
    SubscriptionViewSet,
    ChannelConfigViewSet,
    NotificationViewSet,
    AttemptViewSet,
)

router = DefaultRouter()
router.register(r"templates", NotificationTemplateViewSet, basename="notif-templates")
router.register(r"topics", TopicViewSet, basename="notif-topics")
router.register(r"subscriptions", SubscriptionViewSet, basename="notif-subscriptions")
router.register(r"endpoints", ChannelConfigViewSet, basename="notif-endpoints")
router.register(r"notifications", NotificationViewSet, basename="notifications")
router.register(r"attempts", AttemptViewSet, basename="notif-attempts")

urlpatterns = [
    path("", include(router.urls)),
]
