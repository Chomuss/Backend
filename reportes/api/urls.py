from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .viewsets import (
    ReportDefinitionViewSet, ReportRunViewSet, ReportDeliveryViewSet, ReportSubscriptionViewSet
)

router = DefaultRouter()
router.register(r"definitions", ReportDefinitionViewSet, basename="report-definitions")
router.register(r"runs", ReportRunViewSet, basename="report-runs")
router.register(r"deliveries", ReportDeliveryViewSet, basename="report-deliveries")
router.register(r"subscriptions", ReportSubscriptionViewSet, basename="report-subscriptions")

urlpatterns = [
    path("", include(router.urls)),
]
