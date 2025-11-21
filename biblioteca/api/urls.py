from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .viewsets import (
    AuthorViewSet, PublisherViewSet, CategoryTagViewSet,
    BookViewSet, BookCopyViewSet,
    ReaderViewSet,
    LoanViewSet, ReservationViewSet, FineViewSet,
)

router = DefaultRouter()
router.register(r"authors", AuthorViewSet, basename="authors")
router.register(r"publishers", PublisherViewSet, basename="publishers")
router.register(r"categories", CategoryTagViewSet, basename="categories")
router.register(r"books", BookViewSet, basename="books")
router.register(r"copies", BookCopyViewSet, basename="copies")
router.register(r"readers", ReaderViewSet, basename="readers")
router.register(r"loans", LoanViewSet, basename="loans")
router.register(r"reservations", ReservationViewSet, basename="reservations")
router.register(r"fines", FineViewSet, basename="fines")

urlpatterns = [
    path("", include(router.urls)),
]
