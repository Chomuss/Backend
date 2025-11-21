from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from ..api.viewsets import (
    CategoryViewSet,
    ItemViewSet,
    LocationViewSet,
    StockMoveViewSet,
    ReservationViewSet,
    InventoryCountViewSet,
)

app_name = "inventario"

router = DefaultRouter()
router.register(r"categories", CategoryViewSet, basename="inv-categories")
router.register(r"items", ItemViewSet, basename="inv-items")
router.register(r"locations", LocationViewSet, basename="inv-locations")
router.register(r"moves", StockMoveViewSet, basename="inv-moves")
router.register(r"reservations", ReservationViewSet, basename="inv-reservations")
router.register(r"counts", InventoryCountViewSet, basename="inv-counts")

urlpatterns = [
    path("", include(router.urls)),
]
