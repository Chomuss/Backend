from __future__ import annotations

from typing import Any, Optional

from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.models import Group, Permission
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from ..models.domain import User
from ..services import commands as cmd
from ..services.validators import PasswordPolicy

UserModel = get_user_model()


# ======================================================
# Grupos y permisos (admin)
# ======================================================
class GroupSerializer(serializers.ModelSerializer):
    permissions = serializers.SlugRelatedField(
        slug_field="codename", many=True, queryset=Permission.objects.all(), required=False
    )
    users_count = serializers.IntegerField(source="user_set.count", read_only=True)

    class Meta:
        model = Group
        fields = ["id", "name", "permissions", "users_count"]


class PermissionSerializer(serializers.ModelSerializer):
    app_label = serializers.CharField(source="content_type.app_label", read_only=True)
    model = serializers.CharField(source="content_type.model", read_only=True)

    class Meta:
        model = Permission
        fields = ["id", "codename", "name", "app_label", "model"]


# ======================================================
# Usuarios — vistas públicas y lectura
# ======================================================
class PublicUserSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = UserModel
        fields = [
            "id",
            "username",
            "display_name",
            "avatar_url",
            "is_teacher",
            "is_guardian",
            "staff_area",
        ]

    def get_display_name(self, obj: User) -> str:
        return obj.get_full_name() or obj.username

    def get_avatar_url(self, obj: User) -> Optional[str]:
        req = self.context.get("request")
        if not obj.avatar:
            return None
        try:
            return req.build_absolute_uri(obj.avatar.url) if req else obj.avatar.url
        except Exception:
            return None


class UserReadSerializer(serializers.ModelSerializer):
    avatar_url = serializers.SerializerMethodField()
    gender_label = serializers.CharField(source="get_gender_display", read_only=True)
    marital_status_label = serializers.CharField(source="get_marital_status_display", read_only=True)
    contact_pref_label = serializers.CharField(source="get_contact_pref_display", read_only=True)
    staff_area_label = serializers.CharField(source="get_staff_area_display", read_only=True)
    account_status_label = serializers.CharField(source="get_account_status_display", read_only=True)
    groups = serializers.SlugRelatedField(slug_field="name", many=True, read_only=True)

    class Meta:
        model = UserModel
        read_only_fields = ("last_login", "date_joined", "is_superuser", "user_permissions")
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "rut",
            "gender",
            "gender_label",
            "marital_status",
            "marital_status_label",
            "date_of_birth",
            "phone",
            "alt_phone",
            "contact_pref",
            "contact_pref_label",
            "language",
            "timezone",
            "bio",
            "avatar_url",
            "is_active",
            "is_staff",
            "is_superuser",
            "is_teacher",
            "is_guardian",
            "is_staff_aux",
            "staff_area",
            "staff_area_label",
            "account_status",
            "account_status_label",
            "groups",
            "last_login",
            "date_joined",
        ]

    def get_avatar_url(self, obj: User) -> Optional[str]:
        req = self.context.get("request")
        if not obj.avatar:
            return None
        try:
            return req.build_absolute_uri(obj.avatar.url) if req else obj.avatar.url
        except Exception:
            return None


# ======================================================
# Usuarios — escritura ADMIN
# ======================================================
class UserAdminWriteSerializer(serializers.Serializer):
    """
    Creación/edición orientada a admin.
    - create → cmd.create_user
    - update → cmd.update_user_basic + cmd.set_roles + cmd.change_account_status + (opcional) cmd.set_password
    - groups por nombre (group_names)
    """
    # básicos
    username = serializers.CharField(required=False)
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)
    rut = serializers.CharField(required=False, allow_blank=True)
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    phone = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    alt_phone = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    contact_pref = serializers.CharField(required=False)
    language = serializers.CharField(required=False)
    timezone = serializers.CharField(required=False)
    bio = serializers.CharField(required=False, allow_blank=True)

    # roles/estado
    is_teacher = serializers.BooleanField(required=False)
    is_guardian = serializers.BooleanField(required=False)
    is_staff_aux = serializers.BooleanField(required=False)
    staff_area = serializers.CharField(required=False)
    account_status = serializers.CharField(required=False)

    # seguridad
    password = serializers.CharField(required=False, write_only=True)
    must_change_password = serializers.BooleanField(required=False)
    is_verified = serializers.BooleanField(required=False)

    # grupos
    group_names = serializers.ListField(
        child=serializers.CharField(), required=False, write_only=True
    )

    def _ctx(self) -> cmd.RequestContext:
        req = self.context.get("request")
        return cmd.RequestContext(
            actor_id=(req.user.id if req and getattr(req, "user", None) and req.user.is_authenticated else None),
            ip_address=req.META.get("REMOTE_ADDR") if req else None,
            user_agent=req.META.get("HTTP_USER_AGENT") if req else None,
        )

    # -------- create --------
    def create(self, validated_data: dict[str, Any]) -> User:
        password = validated_data.pop("password", None)
        group_names = validated_data.pop("group_names", [])
        policy = PasswordPolicy()

        user = cmd.create_user(
            password=password,
            password_policy=policy,
            ctx=self._ctx(),
            **validated_data,
        )

        if group_names:
            groups = list(Group.objects.filter(name__in=group_names))
            user.groups.add(*groups)

        return user

    # -------- update --------
    def update(self, instance: User, validated_data: dict[str, Any]) -> User:
        """
        Orquesta updates en commands, solo si se pasó el campo.
        """
        # 1) básicos
        basic_fields = {k: validated_data[k] for k in [
            "email","first_name","last_name","rut","phone","alt_phone","language","timezone","bio","date_of_birth","contact_pref"
        ] if k in validated_data}

        if basic_fields:
            model_direct = {}
            if "date_of_birth" in basic_fields:
                model_direct["date_of_birth"] = basic_fields.pop("date_of_birth")
            if "bio" in basic_fields:
                model_direct["bio"] = basic_fields.pop("bio")
            if "contact_pref" in basic_fields:
                model_direct["contact_pref"] = basic_fields.pop("contact_pref")

            if model_direct:
                for k, v in model_direct.items():
                    setattr(instance, k, v)
                instance.full_clean()
                instance.save(update_fields=list(model_direct.keys()))

            if basic_fields:
                instance = cmd.update_user_basic(instance.id, ctx=self._ctx(), **basic_fields)

        # 2) roles/área
        role_fields = {k: validated_data[k] for k in [
            "is_teacher","is_guardian","is_staff_aux","staff_area"
        ] if k in validated_data}
        if role_fields:
            instance = cmd.set_roles(instance.id, strict_groups=False, ctx=self._ctx(), **role_fields)

        # 3) estado
        if "account_status" in validated_data:
            instance = cmd.change_account_status(
                instance.id, new_status=validated_data["account_status"], ctx=self._ctx()
            )

        # 4) password
        if "password" in validated_data and validated_data["password"]:
            cmd.set_password(instance.id, new_password=validated_data["password"], policy=PasswordPolicy(), ctx=self._ctx())

        # 5) grupos
        if "group_names" in validated_data:
            names = validated_data["group_names"] or []
            groups = list(Group.objects.filter(name__in=names))
            instance.groups.set(groups)

        instance.refresh_from_db()
        return instance


# ======================================================
# Auto-servicio (perfil propio)
# ======================================================
class SelfUpdateSerializer(serializers.Serializer):
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)
    phone = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    alt_phone = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    contact_pref = serializers.CharField(required=False)
    language = serializers.CharField(required=False)
    timezone = serializers.CharField(required=False)
    bio = serializers.CharField(required=False, allow_blank=True)
    avatar = serializers.ImageField(write_only=True, required=False)

    def update(self, instance: User, validated_data: dict[str, Any]) -> User:
        avatar = validated_data.pop("avatar", None)
        fields_for_basic = {k: validated_data[k] for k in [
            "first_name","last_name","phone","alt_phone","language","timezone"
        ] if k in validated_data}

        if fields_for_basic:
            cmd.update_user_basic(instance.id, ctx=None, **fields_for_basic)

        for extra_field in ("contact_pref", "bio"):
            if extra_field in validated_data:
                setattr(instance, extra_field, validated_data[extra_field])

        if avatar is not None:
            instance.avatar = avatar

        instance.full_clean()
        instance.save()
        return instance


class PasswordChangeSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        user: User = self.context["request"].user
        old = attrs.get("old_password") or ""
        new = attrs.get("new_password") or ""
        if not user.check_password(old):
            raise serializers.ValidationError({"old_password": _("La contraseña actual no es correcta.")})
        password_validation.validate_password(new, user=user)
        return attrs

    def save(self, **kwargs) -> dict[str, Any]:
        user: User = self.context["request"].user
        new = self.validated_data["new_password"]
        cmd.set_password(user.id, new_password=new, policy=PasswordPolicy(), ctx=None)
        return {"ok": True}


# ======================================================
# Flujos de invitación / reset
# ======================================================
class InviteSerializer(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)
    username = serializers.CharField(required=False, allow_blank=True)
    staff_area = serializers.CharField(required=False, allow_blank=True)

    def create(self, validated_data: dict[str, Any]) -> dict[str, Any]:
        res = cmd.invite_user(ctx=None, **validated_data)
        return {"user_id": res.user_id, "email": res.email, "uidb64": res.uidb64, "token": res.token}


class ForcePasswordResetSerializer(serializers.Serializer):
    user_id = serializers.IntegerField()

    def create(self, validated_data: dict[str, Any]) -> dict[str, Any]:
        res = cmd.force_password_reset(validated_data["user_id"], ctx=None)
        return {"user_id": res.user_id, "uidb64": res.uidb64, "token": res.token}
