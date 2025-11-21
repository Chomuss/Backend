# apps/inventario/api/viewsets.py
from __future__ import annotations

from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models.domain import (
    ItemCategory,
    Item,
    Location,
    StockMove,
    Reservation,
    InventoryCount,
)
from .serializers import (
    ItemCategoryReadSerializer,
    ItemCategoryWriteSerializer,
    ItemReadSerializer,
    ItemWriteSerializer,
    LocationReadSerializer,
    LocationWriteSerializer,
    StockMoveReadSerializer,
    StockMoveCreateSerializer,
    StockMoveConfirmSerializer,
    StockMoveCancelSerializer,
    StockMoveCompleteSerializer,
    ReservationReadSerializer,
    ReservationCreateSerializer,
    ReservationCancelSerializer,
    ReservationFulfillSerializer,
    InventoryCountReadSerializer,
    InventoryCountCreateSerializer,
    InventoryCountAddLineSerializer,
    InventoryCountCloseSerializer,
)
from ..schemas import (
    schema_for_category_viewset,
    schema_for_item_viewset,
    schema_for_location_viewset,
    schema_for_movement_viewset,
    schema_for_reservation_viewset,
    schema_for_count_viewset,
)


@schema_for_category_viewset()
class CategoryViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = (
        ItemCategory.objects
        .select_related("parent")
        .all()
        .order_by("parent_id", "name", "id")  
    )
    ordering_fields = ("parent_id", "parent__name", "name", "slug", "id", "created_at")
    search_fields = ("name", "slug", "description")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ItemCategoryWriteSerializer
        return ItemCategoryReadSerializer


@schema_for_item_viewset()
class ItemViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = (
        Item.objects.select_related("category", "default_location")
        .all()
        .order_by("-created_at", "-id")
    )
    search_fields = ("sku", "name", "uom", "status")
    ordering_fields = ("created_at", "updated_at", "sku", "name", "status")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ItemWriteSerializer
        return ItemReadSerializer


@schema_for_location_viewset()
class LocationViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = Location.objects.select_related("parent").all().order_by("path", "id")
    search_fields = ("code", "name", "path", "kind")
    ordering_fields = ("code", "name", "kind", "created_at")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return LocationWriteSerializer
        return LocationReadSerializer


@schema_for_movement_viewset()
class StockMoveViewSet(mixins.ListModelMixin,
                       mixins.RetrieveModelMixin,
                       mixins.CreateModelMixin,
                       viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    queryset = (
        StockMove.objects.select_related("item", "from_location", "to_location")
        .all()
        .order_by("-created_at", "-id")
    )
    search_fields = ("reference", "batch_code", "note", "type", "status", "item__sku")
    ordering_fields = ("created_at", "updated_at", "done_at", "type", "status", "quantity")

    def get_serializer_class(self):
        if self.action == "create":
            return StockMoveCreateSerializer
        return StockMoveReadSerializer

    # ----- Acciones de dominio -----
    @action(detail=True, methods=["post"], url_path="confirm")
    def confirm(self, request, pk=None):
        mv = self.get_object()
        ser = StockMoveConfirmSerializer(data=request.data, context={"move": mv, "request": request})
        ser.is_valid(raise_exception=True)
        data = ser.save()
        return Response(data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        mv = self.get_object()
        ser = StockMoveCancelSerializer(data=request.data, context={"move": mv, "request": request})
        ser.is_valid(raise_exception=True)
        data = ser.save()
        return Response(data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="complete")
    def complete(self, request, pk=None):
        mv = self.get_object()
        ser = StockMoveCompleteSerializer(data=request.data, context={"move": mv, "request": request})
        ser.is_valid(raise_exception=True)
        data = ser.save()
        return Response(data, status=status.HTTP_200_OK)


@schema_for_reservation_viewset()
class ReservationViewSet(mixins.ListModelMixin,
                         mixins.RetrieveModelMixin,
                         mixins.CreateModelMixin,
                         viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    queryset = (
        Reservation.objects.select_related("item", "location")
        .all()
        .order_by("-created_at", "-id")
    )
    search_fields = ("reference", "status", "item__sku", "location__code")
    ordering_fields = ("created_at", "updated_at", "expires_at", "fulfilled_at", "status", "quantity")

    def get_serializer_class(self):
        if self.action == "create":
            return ReservationCreateSerializer
        return ReservationReadSerializer

    # ----- Acciones -----
    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        r = self.get_object()
        ser = ReservationCancelSerializer(data=request.data, context={"reservation": r, "request": request})
        ser.is_valid(raise_exception=True)
        data = ser.save()
        return Response(data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="fulfill")
    def fulfill(self, request, pk=None):
        r = self.get_object()
        ser = ReservationFulfillSerializer(data=request.data, context={"reservation": r, "request": request})
        ser.is_valid(raise_exception=True)
        data = ser.save()
        return Response(data, status=status.HTTP_200_OK)


@schema_for_count_viewset()
class InventoryCountViewSet(mixins.ListModelMixin,
                            mixins.RetrieveModelMixin,
                            mixins.CreateModelMixin,
                            viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    queryset = (
        InventoryCount.objects.select_related("location")
        .prefetch_related("lines__item")
        .all()
        .order_by("-created_at", "-id")
    )
    search_fields = ("note", "status", "location__code", "location__name")
    ordering_fields = ("created_at", "updated_at", "scheduled_at", "closed_at", "status")

    def get_serializer_class(self):
        if self.action == "create":
            return InventoryCountCreateSerializer
        return InventoryCountReadSerializer

    # ----- Acciones -----
    @action(detail=True, methods=["post"], url_path="add-line")
    def add_line(self, request, pk=None):
        c = self.get_object()
        ser = InventoryCountAddLineSerializer(data=request.data, context={"count": c, "request": request})
        ser.is_valid(raise_exception=True)
        data = ser.save()
        return Response(data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="close")
    def close(self, request, pk=None):
        c = self.get_object()
        ser = InventoryCountCloseSerializer(data=request.data, context={"count": c, "request": request})
        ser.is_valid(raise_exception=True)
        data = ser.save()
        return Response(data, status=status.HTTP_200_OK)
