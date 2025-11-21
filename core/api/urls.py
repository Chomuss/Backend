from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from ..api.viewsets import (
    FeatureFlagViewSet,
    SystemSettingViewSet,
    BannerViewSet,
    MaintenanceWindowViewSet,
    ApiTokenViewSet,
    HealthcheckView,
)

router = DefaultRouter()
router.register(r"feature-flags", FeatureFlagViewSet, basename="feature-flags")
router.register(r"settings", SystemSettingViewSet, basename="settings")
router.register(r"banners", BannerViewSet, basename="banners")
router.register(r"maintenance", MaintenanceWindowViewSet, basename="maintenance")
router.register(r"tokens", ApiTokenViewSet, basename="api-tokens")

urlpatterns = [
    path("health/", HealthcheckView.as_view(), name="core-health"),
    path("", include(router.urls)),
]
