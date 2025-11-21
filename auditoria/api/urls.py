from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from ..api.viewsets import AuditEventViewSet, AuditChangeViewSet, AuditDailyStatViewSet

router = DefaultRouter()
router.register(r"events", AuditEventViewSet, basename="audit-events")
router.register(r"changes", AuditChangeViewSet, basename="audit-changes")
router.register(r"stats/daily", AuditDailyStatViewSet, basename="audit-stats-daily")

urlpatterns = [
    path("", include(router.urls)),
]
