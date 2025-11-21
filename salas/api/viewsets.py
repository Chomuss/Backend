from __future__ import annotations

from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models.domain import Space, Booking, SpaceClosure, OccupancyLog
from .filters import SpaceFilter, BookingFilter, ClosureFilter, OccupancyLogFilter
from .serializers import (
    SpaceReadSerializer,
    SpaceWriteSerializer,
    BookingReadSerializer,
    BookingCreateSerializer,
    BookingUpdateSerializer,
    BookingConfirmSerializer,
    BookingCancelSerializer,
    BookingCompleteSerializer,
    SpaceClosureReadSerializer,
    SpaceClosureWriteSerializer,
    OccupancyLogReadSerializer,
)
from ..services import commands as cmd

from ..schemas import (
    schema_for_space_viewset,
    schema_for_booking_viewset,
    schema_for_closure_viewset,
    schema_for_occupancy_viewset,
)


# =========================
# Spaces
# =========================
@schema_for_space_viewset()
class SpaceViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = Space.objects.filter(is_deleted=False).order_by("code")
    filterset_class = SpaceFilter
    search_fields = ("code", "name", "building", "floor")
    ordering_fields = ("code", "name", "capacity", "is_active", "created_at")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return SpaceWriteSerializer
        return SpaceReadSerializer


# =========================
# Bookings
# =========================
@schema_for_booking_viewset()
class BookingViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    filterset_class = BookingFilter
    search_fields = ("title", "purpose", "space__code", "created_by__username")
    ordering_fields = ("start_at", "end_at", "status", "created_at", "updated_at")

    def get_queryset(self):
        return (
            Booking.objects.select_related("space", "layout", "created_by")
            .filter(is_deleted=False)
            .order_by("-start_at", "-id")
        )

    def get_serializer_class(self):
        if self.action == "create":
            return BookingCreateSerializer
        if self.action in {"update", "partial_update"}:
            return BookingUpdateSerializer
        return BookingReadSerializer

    # ---- Acciones de dominio ----
    @action(detail=True, methods=["post"], url_path="confirm")
    def confirm(self, request, pk=None):
        obj = self.get_object()
        ser = BookingConfirmSerializer(data=request.data, context={"request": request, "booking": obj})
        ser.is_valid(raise_exception=True)
        ser.save()
        obj.refresh_from_db()
        return Response(BookingReadSerializer(obj).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        obj = self.get_object()
        ser = BookingCancelSerializer(data=request.data, context={"request": request, "booking": obj})
        ser.is_valid(raise_exception=True)
        ser.save()
        obj.refresh_from_db()
        return Response(BookingReadSerializer(obj).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="complete")
    def complete(self, request, pk=None):
        obj = self.get_object()
        ser = BookingCompleteSerializer(data=request.data, context={"request": request, "booking": obj})
        ser.is_valid(raise_exception=True)
        ser.save()
        obj.refresh_from_db()
        return Response(BookingReadSerializer(obj).data, status=status.HTTP_200_OK)


# =========================
# Space Closures
# =========================
@schema_for_closure_viewset()
class ClosureViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = SpaceClosure.objects.filter(is_deleted=False).order_by("-starts_at", "-id")
    filterset_class = ClosureFilter
    search_fields = ("space__code", "reason")
    ordering_fields = ("starts_at", "ends_at", "created_at")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return SpaceClosureWriteSerializer
        return SpaceClosureReadSerializer


# =========================
# Occupancy
# =========================
@schema_for_occupancy_viewset()
class OccupancyViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    queryset = OccupancyLog.objects.select_related("space", "booking").all().order_by("-start_at", "-id")
    filterset_class = OccupancyLogFilter
    search_fields = ("space__code",)
    ordering_fields = ("start_at", "end_at", "measured_count", "created_at")
    serializer_class = OccupancyLogReadSerializer
