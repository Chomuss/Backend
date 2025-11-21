from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from ..api.viewsets import (
    BlockDefinitionViewSet,
    RoomViewSet,
    TimetableEntryViewSet,
    TimetableExceptionViewSet,
)

router = DefaultRouter()
router.register(r"blocks", BlockDefinitionViewSet, basename="blocks")
router.register(r"rooms", RoomViewSet, basename="rooms")
router.register(r"entries", TimetableEntryViewSet, basename="timetable-entries")
router.register(r"exceptions", TimetableExceptionViewSet, basename="timetable-exceptions")

urlpatterns = [
    path("", include(router.urls)),
]
