from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .viewsets import SpaceViewSet, BookingViewSet, ClosureViewSet, OccupancyViewSet

router = DefaultRouter()
router.register(r"spaces", SpaceViewSet, basename="sala-spaces")
router.register(r"bookings", BookingViewSet, basename="sala-bookings")
router.register(r"closures", ClosureViewSet, basename="sala-closures")
router.register(r"occupancy", OccupancyViewSet, basename="sala-occupancy")

urlpatterns = [
    path("", include(router.urls)),
]
