from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from ..api.viewsets import (
    EnrollmentMovementViewSet,
    EnrollmentViewSet,
    WithdrawalReasonViewSet,
)

router = DefaultRouter()
router.register(r"enrollments", EnrollmentViewSet, basename="enrollments")
router.register(r"enrollment-movements", EnrollmentMovementViewSet, basename="enrollment-movements")
router.register(r"withdrawal-reasons", WithdrawalReasonViewSet, basename="withdrawal-reasons")

urlpatterns = [
    path("", include(router.urls)),
]
