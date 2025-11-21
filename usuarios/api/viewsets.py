from __future__ import annotations

from typing import Any, Optional

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models.choices import AccountStatus
from ..services import commands as cmd
from .serializers import (
    ForcePasswordResetSerializer,
    InviteSerializer,
    PasswordChangeSerializer,
    PublicUserSerializer,
    SelfUpdateSerializer,
    UserAdminWriteSerializer,
    UserReadSerializer,
)
from .permissions import (
    HasScope,
    IsAdminOrSelf,
    IsAuthenticatedAndActive,
)
from .filters import UserFilter
from .throttles import (
    PasswordResetRateThrottle,
    UserInviteRateThrottle,
    UserWriteRateThrottle,
)

UserModel = get_user_model()


# =========================
# Helpers
# =========================
def _ok(data: Any | None = None, **extra) -> Response:
    payload = {"ok": True}
    if data is not None:
        payload["data"] = data
    payload.update(extra)
    return Response(payload, status=status.HTTP_200_OK)


def _error(detail: str, code: int = 400) -> Response:
    return Response({"ok": False, "detail": detail}, status=code)


def _abs_url(request, path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    try:
        return request.build_absolute_uri(path)
    except Exception:
        return path


# =========================
# User CRUD + acciones admin
# =========================
class UserViewSet(viewsets.ModelViewSet):
    """
    CRUD de usuarios + acciones administrativas (roles, grupos, estado, avatar, invitar, bulk).
    """
    queryset = (
        UserModel.objects.all()
        .select_related("profile")
        .prefetch_related("groups")
        .order_by("username")
    )
    filterset_class = UserFilter
    search_fields = ("username", "email", "first_name", "last_name", "rut", "phone", "alt_phone")
    ordering_fields = ("username", "email", "date_joined", "last_login")
    lookup_field = "pk"

    # Permisos y scopes
    permission_classes = [IsAuthenticatedAndActive, HasScope]
    required_scopes = {
        "list": ["users.view"],
        "retrieve": ["users.view"],
        "suggest": ["users.view"],
        "create": ["users.manage"],
        "update": ["users.manage"],
        "partial_update": ["users.manage"],
        "destroy": ["users.manage"],
        "set_roles": ["users.manage"],
        "set_groups": ["users.manage"],
        "status": ["users.manage"],
        "deactivate": ["users.manage"],
        "reactivate": ["users.manage"],
        "avatar": ["users.manage"],
        "remove_avatar": ["users.manage"],
        "invite": ["users.manage"],
        "force_password_reset": ["users.manage"],
        "bulk_status": ["users.manage"],
        "bulk_groups_add": ["users.manage"],
        "bulk_groups_remove": ["users.manage"],
    }
    required_scopes_default = ["users.view"]

    # Throttling por acción
    def get_throttles(self):
        write_actions = {
            "create", "update", "partial_update", "destroy",
            "set_roles", "set_groups", "status", "deactivate", "reactivate",
            "avatar", "remove_avatar", "bulk_status", "bulk_groups_add", "bulk_groups_remove",
        }
        if self.action in write_actions:
            return [UserWriteRateThrottle()]
        if self.action == "invite":
            return [UserInviteRateThrottle()]
        if self.action == "force_password_reset":
            return [PasswordResetRateThrottle()]
        return super().get_throttles()

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return UserAdminWriteSerializer
        if self.action == "list":
            return UserReadSerializer
        return UserReadSerializer

    def get_permissions(self):
        if self.action in {"retrieve", "update", "partial_update"}:
            return [IsAuthenticatedAndActive(), HasScope(), IsAdminOrSelf()]
        return super().get_permissions()

    # ------------------------
    # Acciones utilitarias
    # ------------------------
    @action(detail=False, methods=["get"], url_path="suggest")
    def suggest(self, request, *args, **kwargs):
        q = (request.query_params.get("q") or "").strip()
        limit = int(request.query_params.get("limit") or 10)
        qs = self.filter_queryset(self.get_queryset())
        if q:
            qs = qs.filter(
                Q(username__icontains=q)
                | Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(email__icontains=q)
            )
        qs = qs[: max(1, min(limit, 50))]
        data = [
            {
                "id": u.id,
                "label": u.get_full_name() or u.username,
                "username": u.username,
                "avatar_url": _abs_url(request, u.avatar.url) if getattr(u, "avatar", None) else None,
            }
            for u in qs
        ]
        return _ok(data=data)

    # ------------------------
    # Roles y grupos
    # ------------------------
    @action(detail=True, methods=["post"], url_path="set-roles")
    @transaction.atomic
    def set_roles(self, request, pk=None):
        user = self.get_object()
        payload = request.data or {}
        obj = cmd.set_roles(
            user.id,
            is_teacher=payload.get("is_teacher"),
            is_guardian=payload.get("is_guardian"),
            is_staff_aux=payload.get("is_staff_aux"),
            staff_area=payload.get("staff_area"),
            strict_groups=False,
            ctx=None,
        )
        return _ok(UserReadSerializer(obj, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="set-groups")
    @transaction.atomic
    def set_groups(self, request, pk=None):
        user = self.get_object()
        names = request.data.get("group_names") or []
        if not isinstance(names, list):
            return _error(_("'group_names' debe ser lista."))

        # Crea grupos inexistentes y asigna
        to_create = [n for n in names if not Group.objects.filter(name=n).exists()]
        for n in to_create:
            Group.objects.create(name=n)
        groups = list(Group.objects.filter(name__in=names))
        user.groups.set(groups)
        return _ok(groups=[g.name for g in groups])

    # ------------------------
    # Estado de cuenta
    # ------------------------
    @action(detail=True, methods=["post"], url_path="status")
    @transaction.atomic
    def status(self, request, pk=None):
        user = self.get_object()
        new_status = request.data.get("account_status")
        if new_status not in AccountStatus.values:
            return _error(_("Estado de cuenta inválido."))
        obj = cmd.change_account_status(user.id, new_status=new_status, ctx=None)
        return _ok(UserReadSerializer(obj, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="deactivate")
    @transaction.atomic
    def deactivate(self, request, pk=None):
        user = self.get_object()
        obj = cmd.change_account_status(user.id, new_status=AccountStatus.DEACTIVATED, ctx=None)
        return _ok(is_active=obj.is_active, account_status=obj.account_status)

    @action(detail=True, methods=["post"], url_path="reactivate")
    @transaction.atomic
    def reactivate(self, request, pk=None):
        user = self.get_object()
        if user.account_status == AccountStatus.LOCKED:
            return _error(_("No se puede reactivar una cuenta bloqueada manualmente."), 403)
        obj = cmd.change_account_status(user.id, new_status=AccountStatus.ACTIVE, ctx=None)
        return _ok(is_active=obj.is_active, account_status=obj.account_status)

    # ------------------------
    # Avatar
    # ------------------------
    @action(detail=True, methods=["post"], url_path="avatar")
    @transaction.atomic
    def avatar(self, request, pk=None):
        user = self.get_object()
        file = request.FILES.get("avatar")
        if not file:
            return _error(_("Falta archivo 'avatar'."))
        user.avatar = file
        user.full_clean()
        user.save(update_fields=["avatar"])
        return _ok(avatar_url=_abs_url(request, user.avatar.url))

    @action(detail=True, methods=["post"], url_path="avatar/remove")
    @transaction.atomic
    def remove_avatar(self, request, pk=None):
        user = self.get_object()
        if user.avatar:
            user.avatar.delete(save=False)
            user.avatar = None
            user.save(update_fields=["avatar"])
        return _ok()

    # ------------------------
    # Invitaciones y reset forzado
    # ------------------------
    @action(detail=False, methods=["post"], url_path="invite")
    @transaction.atomic
    def invite(self, request):
        s = InviteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        res = s.save()
        return _ok(detail=_("Usuario invitado."), **res)

    @action(detail=True, methods=["post"], url_path="force-password-reset")
    @transaction.atomic
    def force_password_reset(self, request, pk=None):
        s = ForcePasswordResetSerializer(data={"user_id": pk})
        s.is_valid(raise_exception=True)
        res = s.save()
        return _ok(detail=_("Reset forzado emitido."), **res)

    # ------------------------
    # Operaciones masivas
    # ------------------------
    @action(detail=False, methods=["post"], url_path="bulk/status")
    @transaction.atomic
    def bulk_status(self, request):
        ids = request.data.get("ids") or []
        new_status = request.data.get("account_status")
        if not isinstance(ids, list) or not ids:
            return _error(_("'ids' debe ser lista no vacía."))
        if new_status not in AccountStatus.values:
            return _error(_("Estado de cuenta inválido."))
        updated = 0
        for uid in ids:
            try:
                cmd.change_account_status(int(uid), new_status=new_status, ctx=None)
                updated += 1
            except Exception:
                continue
        return _ok(updated=updated)

    @action(detail=False, methods=["post"], url_path="bulk/groups/add")
    @transaction.atomic
    def bulk_groups_add(self, request):
        ids = request.data.get("ids") or []
        names = request.data.get("group_names") or []
        if not isinstance(ids, list) or not ids:
            return _error(_("'ids' debe ser lista no vacía."))
        if not isinstance(names, list) or not names:
            return _error(_("'group_names' debe ser lista no vacía."))

        for n in names:
            Group.objects.get_or_create(name=n)

        users = list(self.get_queryset().filter(id__in=ids).prefetch_related("groups"))
        for u in users:
            current = set(u.groups.values_list("name", flat=True))
            desired = sorted(current.union(names))
            u.groups.set(Group.objects.filter(name__in=desired))
        return _ok(count=len(users))

    @action(detail=False, methods=["post"], url_path="bulk/groups/remove")
    @transaction.atomic
    def bulk_groups_remove(self, request):
        ids = request.data.get("ids") or []
        names = request.data.get("group_names") or []
        if not isinstance(ids, list) or not ids:
            return _error(_("'ids' debe ser lista no vacía."))
        if not isinstance(names, list) or not names:
            return _error(_("'group_names' debe ser lista no vacía."))

        names_set = set(names)
        users = list(self.get_queryset().filter(id__in=ids).prefetch_related("groups"))
        for u in users:
            current = set(u.groups.values_list("name", flat=True))
            desired = sorted(current - names_set)
            u.groups.set(Group.objects.filter(name__in=desired))
        return _ok(count=len(users))


# =========================
# Perfil propio (me/)
# =========================
class MeView(APIView):
    permission_classes = [IsAuthenticatedAndActive]

    def get(self, request, *args, **kwargs):
        return _ok(UserReadSerializer(request.user, context={"request": request}).data)

    @transaction.atomic
    def put(self, request, *args, **kwargs):
        return self._update(request, partial=False)

    @transaction.atomic
    def patch(self, request, *args, **kwargs):
        return self._update(request, partial=True)

    def _update(self, request, *, partial: bool):
        s = SelfUpdateSerializer(instance=request.user, data=request.data, partial=partial, context={"request": request})
        s.is_valid(raise_exception=True)
        user = s.save()
        return _ok(UserReadSerializer(user, context={"request": request}).data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticatedAndActive]
    throttle_classes = [UserWriteRateThrottle]

    def post(self, request, *args, **kwargs):
        s = PasswordChangeSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        s.save()
        return _ok()


# =========================
# Perfil público (lectura)
# =========================
class PublicUserViewSet(mixins.RetrieveModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = UserModel.objects.filter(is_active=True).select_related("profile")
    serializer_class = PublicUserSerializer
    permission_classes = [AllowAny]
    search_fields = ("username", "first_name", "last_name")
    ordering_fields = ("username", "first_name", "last_name")
