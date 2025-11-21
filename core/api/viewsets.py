from __future__ import annotations

import socket
from typing import Any, Dict

from django.db import transaction, connection
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters as drf_filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models.domain import (
    FeatureFlag,
    SystemSetting,
    BannerMessage,
    MaintenanceWindow,
    ApiToken,
    CoreLock,
)
from ..api.serializers import (
    FeatureFlagReadSerializer,
    FeatureFlagWriteSerializer,
    SystemSettingReadSerializer,
    SystemSettingWriteSerializer,
    BannerReadSerializer,
    BannerWriteSerializer,
    MaintenanceReadSerializer,
    MaintenanceCreateSerializer,
    MaintenanceCancelSerializer,
    ApiTokenReadSerializer,
    ApiTokenCreateSerializer,
    ApiTokenRevokeSerializer,
    LockReadSerializer,
    LockAcquireSerializer,
    LockRefreshSerializer,
    LockReleaseSerializer,
)
from ..api.filters import (
    FeatureFlagFilter,
    SystemSettingFilter,
    BannerFilter,
    MaintenanceFilter,
    ApiTokenFilter,
)

try:
    from ..schemas import (
        schema_for_featureflag_viewset,
        schema_for_setting_viewset,
        schema_for_banner_viewset,
        schema_for_maintenance_viewset,
        schema_for_health_endpoint,
        schema_for_lock_viewset,
    )
except Exception:
    def _noop():
        def deco(cls):
            return cls
        return deco
    schema_for_featureflag_viewset = _noop
    schema_for_setting_viewset = _noop
    schema_for_banner_viewset = _noop
    schema_for_maintenance_viewset = _noop
    schema_for_health_endpoint = _noop
    schema_for_lock_viewset = _noop


def _permission_classes_for(method: str):
    """Lectura autenticada, mutación sólo admin."""
    if method in ("GET", "HEAD", "OPTIONS"):
        return [IsAuthenticated()]
    return [IsAdminUser()]


# -------------------------------------------------------------------
# Feature Flags
# -------------------------------------------------------------------
@schema_for_featureflag_viewset()
class FeatureFlagViewSet(viewsets.ModelViewSet):
    queryset = FeatureFlag.objects.filter(is_deleted=False)
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = FeatureFlagFilter
    search_fields = ("slug", "name", "description")
    ordering_fields = ("slug", "environment", "updated_at", "is_enabled", "rollout_percentage")
    ordering = ("slug",)

    def get_permissions(self):
        return _permission_classes_for(self.request.method)

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return FeatureFlagWriteSerializer
        return FeatureFlagReadSerializer

    @action(detail=True, methods=["post"], url_path="enable")
    @transaction.atomic
    def enable(self, request, pk=None):
        obj: FeatureFlag = self.get_object()
        obj.is_enabled = True
        obj.save(update_fields=["is_enabled", "updated_at"])
        return Response({"ok": True, "is_enabled": True})

    @action(detail=True, methods=["post"], url_path="disable")
    @transaction.atomic
    def disable(self, request, pk=None):
        obj: FeatureFlag = self.get_object()
        obj.is_enabled = False
        obj.save(update_fields=["is_enabled", "updated_at"])
        return Response({"ok": True, "is_enabled": False})

    @action(detail=True, methods=["post"], url_path="toggle")
    @transaction.atomic
    def toggle(self, request, pk=None):
        obj: FeatureFlag = self.get_object()
        obj.is_enabled = not obj.is_enabled
        obj.save(update_fields=["is_enabled", "updated_at"])
        return Response({"ok": True, "is_enabled": obj.is_enabled})

    @action(detail=True, methods=["post"], url_path="rollout")
    @transaction.atomic
    def rollout(self, request, pk=None):
        try:
            pct = int(request.data.get("rollout_percentage", 100))
        except Exception:
            return Response({"detail": "rollout_percentage inválido."}, status=status.HTTP_400_BAD_REQUEST)
        if pct < 0 or pct > 100:
            return Response({"detail": "rollout_percentage debe estar entre 0 y 100."},
                            status=status.HTTP_400_BAD_REQUEST)
        obj: FeatureFlag = self.get_object()
        obj.rollout_percentage = pct
        obj.save(update_fields=["rollout_percentage", "updated_at"])
        return Response({"ok": True, "rollout_percentage": pct})


# -------------------------------------------------------------------
# System Settings
# -------------------------------------------------------------------
@schema_for_setting_viewset()
class SystemSettingViewSet(viewsets.ModelViewSet):
    queryset = SystemSetting.objects.filter(is_deleted=False)
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = SystemSettingFilter
    search_fields = ("key", "description")
    ordering_fields = ("key", "type", "created_at", "updated_at", "is_secret")
    ordering = ("key",)

    def get_permissions(self):
        return _permission_classes_for(self.request.method)

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return SystemSettingWriteSerializer
        return SystemSettingReadSerializer

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx

    def perform_destroy(self, instance: SystemSetting):
        instance.delete()


# -------------------------------------------------------------------
# Banners
# -------------------------------------------------------------------
@schema_for_banner_viewset()
class BannerViewSet(viewsets.ModelViewSet):
    queryset = BannerMessage.objects.filter(is_deleted=False)
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = BannerFilter
    search_fields = ("title", "message")
    ordering_fields = ("level", "starts_at", "ends_at", "created_at")
    ordering = ("-created_at",)

    def get_permissions(self):
        return _permission_classes_for(self.request.method)

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return BannerWriteSerializer
        return BannerReadSerializer

    def perform_destroy(self, instance: BannerMessage):
        instance.delete()


# -------------------------------------------------------------------
# Maintenance Windows
# -------------------------------------------------------------------
@schema_for_maintenance_viewset()
class MaintenanceWindowViewSet(viewsets.ModelViewSet):
    queryset = MaintenanceWindow.objects.filter(is_deleted=False)
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = MaintenanceFilter
    search_fields = ("reason",)
    ordering_fields = ("starts_at", "ends_at", "created_at")
    ordering = ("-starts_at",)
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_permissions(self):
        return _permission_classes_for(self.request.method)

    def get_serializer_class(self):
        if self.action == "create":
            return MaintenanceCreateSerializer
        return MaintenanceReadSerializer

    def perform_destroy(self, instance: MaintenanceWindow):
        instance.delete()

    @action(detail=True, methods=["post"], url_path="cancel")
    @transaction.atomic
    def cancel(self, request, pk=None):
        window = self.get_object()
        s = MaintenanceCancelSerializer(data=request.data, context={"window": window})
        s.is_valid(raise_exception=True)
        res = s.save()
        return Response(res)


# -------------------------------------------------------------------
# API Tokens
# -------------------------------------------------------------------
class ApiTokenViewSet(viewsets.ModelViewSet):
    queryset = ApiToken.objects.filter(is_deleted=False)
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = ApiTokenFilter
    search_fields = ("name", "scope", "last4")
    ordering_fields = ("is_active", "expires_at", "last_used_at", "created_at")
    ordering = ("-created_at",)
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_permissions(self):
        return [IsAdminUser()]

    def get_serializer_class(self):
        if self.action == "create":
            return ApiTokenCreateSerializer
        return ApiTokenReadSerializer

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx

    def perform_destroy(self, instance: ApiToken):
        instance.delete()

    @action(detail=True, methods=["post"], url_path="revoke")
    @transaction.atomic
    def revoke(self, request, pk=None):
        tok = self.get_object()
        s = ApiTokenRevokeSerializer(data=request.data, context={"token": tok})
        s.is_valid(raise_exception=True)
        res = s.save()
        return Response(res)

    @action(detail=True, methods=["post"], url_path="touch")
    @transaction.atomic
    def touch(self, request, pk=None):
        tok: ApiToken = self.get_object()
        tok.last_used_at = timezone.now()
        tok.last_used_by = request.META.get("HTTP_USER_AGENT", "")[:140]
        tok.save(update_fields=["last_used_at", "last_used_by", "updated_at"])
        return Response({"ok": True, "last_used_at": tok.last_used_at})


# -------------------------------------------------------------------
# Core Locks
# -------------------------------------------------------------------
@schema_for_lock_viewset()
class CoreLockViewSet(viewsets.ModelViewSet):
    queryset = CoreLock.objects.all()
    serializer_class = LockReadSerializer
    permission_classes = [IsAdminUser]
    filter_backends = [drf_filters.OrderingFilter]
    ordering_fields = ("acquired_at", "ttl_seconds")
    ordering = ("-acquired_at",)

    @action(detail=False, methods=["post"], url_path="acquire")
    @transaction.atomic
    def acquire(self, request):
        s = LockAcquireSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        res = s.save()
        return Response(res)

    @action(detail=True, methods=["post"], url_path="refresh")
    @transaction.atomic
    def refresh(self, request, pk=None):
        lock = self.get_object()
        s = LockRefreshSerializer(data=request.data, context={"name": lock.name})
        s.is_valid(raise_exception=True)
        res = s.save()
        return Response(res)

    @action(detail=True, methods=["post"], url_path="release")
    @transaction.atomic
    def release(self, request, pk=None):
        lock = self.get_object()
        s = LockReleaseSerializer(data=request.data, context={"name": lock.name})
        s.is_valid(raise_exception=True)
        res = s.save()
        return Response(res)


# -------------------------------------------------------------------
# Health endpoint
# -------------------------------------------------------------------
@schema_for_health_endpoint()
class HealthcheckView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        details: Dict[str, Any] = {}
        ok = True

        # DB
        try:
            with connection.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            details["db"] = {"ok": True}
        except Exception as e:
            ok = False
            details["db"] = {"ok": False, "error": str(e)}

        # Flags fuera de ventana (warning)
        out_of_window = FeatureFlag.objects.filter(
            is_enabled=True, ends_at__isnull=False, ends_at__lt=timezone.now()
        ).count()
        details["flags"] = {"ok": out_of_window == 0, "enabled_out_of_window": out_of_window}

        # Mantenimiento activo
        now = timezone.now()
        maint = list(
            MaintenanceWindow.objects.filter(
                is_deleted=False, starts_at__lte=now, ends_at__gte=now
            ).values("id", "scope", "starts_at", "ends_at", "reason")
        )
        details["maintenance"] = {"ok": True, "active": maint}

        return Response(
            {
                "ok": ok,
                "warnings": (["FeatureFlags activos fuera de ventana"] if out_of_window else []),
                "details": details,
                "timestamp": timezone.now().isoformat(),
                "host": socket.gethostname(),
            }
        )
