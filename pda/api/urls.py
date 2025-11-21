from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .viewsets import (
    MeViewSet,
    DeviceViewSet,
    PreferenceViewSet,
    ShortcutViewSet,
    FeedViewSet,
)

app_name = "pda"

router = DefaultRouter()
router.register(r"me", MeViewSet, basename="pda-me")
router.register(r"devices", DeviceViewSet, basename="pda-devices")
router.register(r"preferences", PreferenceViewSet, basename="pda-preferences")
router.register(r"shortcuts", ShortcutViewSet, basename="pda-shortcuts")
router.register(r"feed", FeedViewSet, basename="pda-feed")

urlpatterns = [
    path("", include(router.urls)),
]
