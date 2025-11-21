from __future__ import annotations

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import SearchFilter, OrderingFilter
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models.domain import (
    Device,
    UserPreference,
    Shortcut,
    FeedItem,
    FeedRead,
)
from ..services import commands as cmd
from .permissions import IsOwnerOrStaff, IsPDAAdmin
from .filters import DeviceFilter, PreferenceFilter, ShortcutFilter
from .throttles import DeviceRegisterThrottle, FeedThrottle
from .serializers import (
    DeviceReadSerializer,
    DeviceWriteSerializer,
    PreferenceReadSerializer,
    PreferenceWriteSerializer,
    ShortcutReadSerializer,
    ShortcutWriteSerializer,
    FeedItemReadSerializer,
)


# =========================
# perfil y acciones propias
# =========================
class MeViewSet(viewsets.GenericViewSet):
    """
    ViewSet “ligero” para acciones del usuario actual.
    Usamos GenericViewSet para tener paginación disponible.
    """
    permission_classes = [IsAuthenticated]
    throttle_classes = [] 

    @action(detail=False, methods=["get"], url_path="profile")
    def profile(self, request):
        u = request.user
        data = {
            "id": u.id,
            "username": u.get_username(),
            "first_name": getattr(u, "first_name", ""),
            "last_name": getattr(u, "last_name", ""),
            "email": getattr(u, "email", ""),
            "is_staff": getattr(u, "is_staff", False),
            "last_login": getattr(u, "last_login", None),
        }
        return Response(data)

    @action(
        detail=False,
        methods=["post"],
        url_path="devices/register",
        throttle_classes=[DeviceRegisterThrottle],
    )
    def register_device(self, request):
        ser = DeviceWriteSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        res = cmd.register_device(user=request.user, **ser.validated_data)
        if not res.ok:
            return Response({"detail": res.detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response(DeviceReadSerializer(res.data).data, status=status.HTTP_201_CREATED)

    @action(
        detail=False,
        methods=["post"],
        url_path="devices/heartbeat",
        throttle_classes=[DeviceRegisterThrottle],
    )
    def heartbeat(self, request):
        device_uid = request.data.get("device_uid", "")
        app_version = request.data.get("app_version")
        last_ip = request.META.get("REMOTE_ADDR", None)
        res = cmd.heartbeat(device_uid=device_uid, app_version=app_version, last_ip=last_ip)
        if not res.ok:
            return Response({"detail": res.detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response(DeviceReadSerializer(res.data).data)

    # ---- Feed "mi inicio" ----
    @action(
        detail=False,
        methods=["get"],
        url_path="feed",
        throttle_classes=[FeedThrottle],
    )
    def my_feed(self, request):
        user = request.user
        ts_now = timezone.now() 
        base = FeedItem.objects.filter(is_deleted=False).filter(
            Q(starts_at__isnull=True) | Q(starts_at__lte=ts_now),
            Q(ends_at__isnull=True) | Q(ends_at__gte=ts_now),
        )
        read_qs = FeedRead.objects.filter(user_id=user.id, feed_item_id=OuterRef("pk"))
        qs = base.annotate(
            _has_read=Exists(read_qs.filter(read_at__isnull=False)),
            _dismissed=Exists(read_qs.filter(dismissed_at__isnull=False)),
            _pinned=Exists(read_qs.filter(pinned=True)),
        ).order_by("-priority", "-starts_at", "-id")

        page = self.paginate_queryset(qs)
        ser = FeedItemReadSerializer(page or qs, many=True, context={"request": request, "user": user})
        if page is not None:
            return self.get_paginated_response(ser.data)
        return Response(ser.data)

    @action(detail=True, methods=["post"], url_path="feed/read", throttle_classes=[FeedThrottle])
    def mark_read(self, request, pk=None):
        res = cmd.mark_feed_read(user=request.user, feed_item_id=int(pk))
        if not res.ok:
            return Response({"detail": res.detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"ok": True})

    @action(detail=True, methods=["post"], url_path="feed/dismiss", throttle_classes=[FeedThrottle])
    def dismiss(self, request, pk=None):
        res = cmd.dismiss_feed(user=request.user, feed_item_id=int(pk))
        if not res.ok:
            return Response({"detail": res.detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"ok": True})

    @action(detail=True, methods=["post"], url_path="feed/pin", throttle_classes=[FeedThrottle])
    def pin(self, request, pk=None):
        res = cmd.set_feed_pin(user=request.user, feed_item_id=int(pk), pinned=True)
        if not res.ok:
            return Response({"detail": res.detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"ok": True})

    @action(detail=True, methods=["post"], url_path="feed/unpin", throttle_classes=[FeedThrottle])
    def unpin(self, request, pk=None):
        res = cmd.set_feed_pin(user=request.user, feed_item_id=int(pk), pinned=False)
        if not res.ok:
            return Response({"detail": res.detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"ok": True})


# =========================
# Devices
# =========================
class DeviceViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsOwnerOrStaff]
    queryset = (
        Device.objects
        .filter(is_deleted=False)
        .select_related("user")
        .order_by("-last_seen", "-id")
    )
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = DeviceFilter
    search_fields = ("device_uid", "name", "brand", "model", "app_version", "user__username")
    ordering_fields = ("last_seen", "created_at", "app_version", "status", "platform")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return DeviceWriteSerializer
        return DeviceReadSerializer

    def perform_create(self, serializer):
        res = cmd.register_device(user=self.request.user, **serializer.validated_data)
        if not res.ok:
            raise ValueError(res.detail)
        serializer.instance = res.data

    @action(detail=True, methods=["post"], url_path="set-status", permission_classes=[IsAuthenticated, IsPDAAdmin])
    def set_status(self, request, pk=None):
        dev = self.get_object()
        new_status = (request.data.get("status") or "").upper()
        res = cmd.set_device_status(device_uid=dev.device_uid, status=new_status)
        if not res.ok:
            return Response({"detail": res.detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response(DeviceReadSerializer(res.data).data)

    @action(detail=True, methods=["post"], url_path="heartbeat", throttle_classes=[DeviceRegisterThrottle])
    def ping(self, request, pk=None):
        dev = self.get_object()
        app_version = request.data.get("app_version")
        last_ip = request.META.get("REMOTE_ADDR", None)
        res = cmd.heartbeat(device_uid=dev.device_uid, app_version=app_version, last_ip=last_ip)
        if not res.ok:
            return Response({"detail": res.detail}, status=status.HTTP_400_BAD_REQUEST)
        return Response(DeviceReadSerializer(res.data).data)


# =========================
# Preferences (propias + staff)
# =========================
class PreferenceViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsOwnerOrStaff]
    queryset = UserPreference.objects.select_related("user").order_by("-updated_at", "-id")
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = PreferenceFilter
    search_fields = ("key", "value", "user__username")
    ordering_fields = ("updated_at", "scope", "key")

    def get_queryset(self):
        qs = super().get_queryset()
        if not self.request.user.is_staff:
            qs = qs.filter(user_id=self.request.user.id)
        return qs

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return PreferenceWriteSerializer
        return PreferenceReadSerializer

    def perform_create(self, serializer):
        payload = dict(serializer.validated_data)
        payload["user"] = self.request.user
        res = cmd.set_preference(**payload)
        if not res.ok:
            raise ValueError(res.detail)
        serializer.instance = res.data


# =========================
# Shortcuts
# =========================
class ShortcutViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsOwnerOrStaff]
    queryset = (
        Shortcut.objects
        .filter(is_deleted=False)
        .order_by("sort_order", "id")
    )
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = ShortcutFilter
    search_fields = ("title", "slug", "url", "deeplink")
    ordering_fields = ("sort_order", "title", "slug", "is_active", "created_at", "updated_at", "id")
    ordering = ("sort_order", "id")

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return ShortcutWriteSerializer
        return ShortcutReadSerializer

    def perform_create(self, serializer):
        obj = Shortcut.objects.create(**serializer.validated_data)
        serializer.instance = obj


# =========================
# Feed
# =========================
class FeedViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    throttle_classes = [FeedThrottle]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ("title", "body")
    ordering_fields = ("priority", "starts_at", "created_at")

    def get_queryset(self):
        user = self.request.user
        ts_now = timezone.now()
        base = FeedItem.objects.filter(is_deleted=False).filter(
            Q(starts_at__isnull=True) | Q(starts_at__lte=ts_now),
            Q(ends_at__isnull=True) | Q(ends_at__gte=ts_now),
        )
        read_qs = FeedRead.objects.filter(user_id=user.id, feed_item_id=OuterRef("pk"))
        return base.annotate(
            _has_read=Exists(read_qs.filter(read_at__isnull=False)),
            _dismissed=Exists(read_qs.filter(dismissed_at__isnull=False)),
            _pinned=Exists(read_qs.filter(pinned=True)),
        ).order_by("-priority", "-starts_at", "-id")

    serializer_class = FeedItemReadSerializer
