from __future__ import annotations

from typing import Any, Iterable

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from ..models.domain import (
    Observation,
    ObservationTag,
    ObservationAttachment,
    FollowUp,
    Action,
    Referral,
    RiskSnapshot,
)
from ..services import commands as cmd
from ..services.validators import (
    validate_observation_payload,
    validate_followup_payload,
    validate_action_payload,
    validate_attachment,
)
from ..policies import (
    require_edit_permission,
)

User = get_user_model()


# ======================================================
# Helpers
# ======================================================
def _ensure_ok(res: cmd.CommandResult):
    if not res.ok:
        raise ValidationError(res.detail or "Operación no permitida.")
    return res.data


def _validate_files(files: Iterable[Any]):
    for f in files or []:
        validate_attachment(f)


# ======================================================
# Read serializers
# ======================================================
class ObservationTagReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ObservationTag
        fields = ["id", "name", "slug", "active"]


class ObservationAttachmentReadSerializer(serializers.ModelSerializer):
    uploaded_by_username = serializers.CharField(source="uploaded_by.username", read_only=True)

    class Meta:
        model = ObservationAttachment
        fields = ["id", "title", "file", "content_type", "size", "uploaded_by", "uploaded_by_username", "created_at"]


class FollowUpReadSerializer(serializers.ModelSerializer):
    responsible_username = serializers.CharField(source="responsible.username", read_only=True)

    class Meta:
        model = FollowUp
        fields = [
            "id", "title", "notes", "due_at", "status",
            "responsible", "responsible_username", "completed_at",
            "created_at", "updated_at",
        ]


class ActionReadSerializer(serializers.ModelSerializer):
    responsible_username = serializers.CharField(source="responsible.username", read_only=True)

    class Meta:
        model = Action
        fields = [
            "id", "type", "description", "responsible", "responsible_username",
            "due_at", "compliance", "fulfilled_at",
            "created_at", "updated_at",
        ]


class ReferralReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Referral
        fields = ["id", "type", "notes", "target_ct", "target_id", "created_at"]


class RiskSnapshotReadSerializer(serializers.ModelSerializer):
    student_label = serializers.SerializerMethodField()
    period_label = serializers.SerializerMethodField()

    class Meta:
        model = RiskSnapshot
        fields = ["id", "student", "student_label", "period", "period_label", "score", "level", "source", "updated_at"]

    def get_student_label(self, obj):
        try:
            return str(obj.student)
        except Exception:
            return obj.student_id

    def get_period_label(self, obj):
        try:
            return str(obj.period)
        except Exception:
            return obj.period_id


class ObservationReadSerializer(serializers.ModelSerializer):
    author_username = serializers.CharField(source="author.username", read_only=True)
    coauthor_username = serializers.CharField(source="coauthor.username", read_only=True)
    assigned_to_username = serializers.CharField(source="assigned_to.username", read_only=True)

    student_label = serializers.SerializerMethodField()
    course_label = serializers.SerializerMethodField()

    tags = ObservationTagReadSerializer(many=True, read_only=True)
    attachments = ObservationAttachmentReadSerializer(many=True, read_only=True)
    followups = FollowUpReadSerializer(many=True, read_only=True)
    actions = ActionReadSerializer(many=True, read_only=True)
    referrals = ReferralReadSerializer(many=True, read_only=True)


    class Meta:
        model = Observation
        fields = [
            "id",
            "student", "student_label",
            "period", "course", "course_label",
            "author", "author_username",
            "coauthor", "coauthor_username",
            "assigned_to", "assigned_to_username",
            "type", "status", "severity",
            "title", "summary", "occurred_at",
            "sensitive", "visibility_scope",
            "consent_status", "consent_record",
            "details",
            "tags", "attachments", "followups", "actions", "referrals", "share_logs",
            "shared_with_guardians", "last_shared_at", "referred_to",
            "created_at", "updated_at",
        ]
        read_only_fields = fields

    def get_student_label(self, obj):
        try:
            return str(obj.student)
        except Exception:
            return obj.student_id

    def get_course_label(self, obj):
        try:
            return str(obj.course) if obj.course_id else None
        except Exception:
            return obj.course_id


# ======================================================
# Write serializers (creación/edición)
# ======================================================
class ObservationCreateSerializer(serializers.Serializer):
    student_id = serializers.IntegerField()
    period_id = serializers.IntegerField(required=False, allow_null=True)
    course_id = serializers.IntegerField(required=False, allow_null=True)

    title = serializers.CharField(max_length=140)
    summary = serializers.CharField()

    type = serializers.CharField(default="ACADEMICA")
    severity = serializers.CharField(default="BAJA")
    status = serializers.CharField(default="ABIERTA")
    visibility_scope = serializers.CharField(default="EQUIPO_CURSO")

    consent_status = serializers.CharField(default="NO_APLICA")
    consent_record = serializers.CharField(required=False, allow_blank=True)

    sensitive = serializers.BooleanField(default=False)
    shared_with_guardians = serializers.BooleanField(default=False)
    occurred_at = serializers.DateTimeField(required=False)

    assigned_to_id = serializers.IntegerField(required=False, allow_null=True)
    coauthor_id = serializers.IntegerField(required=False, allow_null=True)

    details = serializers.JSONField(required=False)
    tag_slugs = serializers.ListField(child=serializers.CharField(), required=False)
    files = serializers.ListField(child=serializers.FileField(), required=False)

    def validate(self, attrs):
        validate_observation_payload(
            type=attrs.get("type", "ACADEMICA"),
            status=attrs.get("status", "ABIERTA"),
            severity=attrs.get("severity", "BAJA"),
            title=attrs.get("title", ""),
            summary=attrs.get("summary", ""),
            visibility_scope=attrs.get("visibility_scope", "EQUIPO_CURSO"),
            consent_status=attrs.get("consent_status", "NO_APLICA"),
            sensitive=attrs.get("sensitive", False),
            shared_with_guardians=attrs.get("shared_with_guardians", False),
            occurred_at=attrs.get("occurred_at"),
        )
        _validate_files(attrs.get("files"))
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        files = validated_data.pop("files", [])
        tag_slugs = validated_data.pop("tag_slugs", [])
        coauthor_id = validated_data.pop("coauthor_id", None)

        res = cmd.create_observation(
            author=request.user,
            tag_slugs=tag_slugs,
            **validated_data,
        )
        obs = _ensure_ok(res)

        if coauthor_id:
            obs.coauthor_id = coauthor_id
            obs.save(update_fields=["coauthor", "updated_at"])

        for f in files or []:
            _ensure_ok(cmd.add_attachment(observation_id=obs.id, file=f, uploaded_by=request.user, title=f.name))

        return obs


class ObservationUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=140, required=False)
    summary = serializers.CharField(required=False)
    type = serializers.CharField(required=False)
    severity = serializers.CharField(required=False)
    status = serializers.CharField(required=False)
    visibility_scope = serializers.CharField(required=False)
    consent_status = serializers.CharField(required=False)
    consent_record = serializers.CharField(required=False, allow_blank=True)
    sensitive = serializers.BooleanField(required=False)
    shared_with_guardians = serializers.BooleanField(required=False)
    occurred_at = serializers.DateTimeField(required=False)
    assigned_to_id = serializers.IntegerField(required=False, allow_null=True)
    tag_slugs = serializers.ListField(child=serializers.CharField(), required=False)

    def validate(self, attrs):
        return attrs

    def update(self, instance: Observation, validated_data):
        request = self.context["request"]
        require_edit_permission(request.user, instance)
        res = cmd.update_observation(observation_id=instance.id, actor=request.user, patch=validated_data)
        return _ensure_ok(res)


# ======================================================
# Comandos específicos
# ======================================================
class ObservationShareSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        request = self.context["request"]
        require_edit_permission(request.user, obs)
        res = cmd.share_observation_to_guardians(
            observation_id=obs.id, actor=request.user,
            reason=self.validated_data.get("reason", ""), notes=self.validated_data.get("notes", "")
        )
        _ensure_ok(res)
        return {"ok": True}


class ObservationReassignSerializer(serializers.Serializer):
    to_user_id = serializers.IntegerField(required=False, allow_null=True)

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        request = self.context["request"]
        require_edit_permission(request.user, obs)
        res = cmd.reassign_observation(observation_id=obs.id, to_user_id=self.validated_data.get("to_user_id"))
        _ensure_ok(res)
        return {"ok": True}


class ObservationCloseSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        request = self.context["request"]
        require_edit_permission(request.user, obs)
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        res = cmd.close_observation(observation_id=obs.id)
        _ensure_ok(res)
        return {"ok": True}


class ObservationReopenSerializer(serializers.Serializer):
    to_status = serializers.CharField(default="EN_GESTION")

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        request = self.context["request"]
        require_edit_permission(request.user, obs)
        res = cmd.reopen_observation(observation_id=obs.id, to_status=self.validated_data.get("to_status", "EN_GESTION"))
        _ensure_ok(res)
        return {"ok": True}


class AttachmentUploadSerializer(serializers.Serializer):
    files = serializers.ListField(child=serializers.FileField())

    def validate(self, attrs):
        _validate_files(attrs.get("files"))
        return attrs

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        request = self.context["request"]
        require_edit_permission(request.user, obs)
        created_ids = []
        for f in self.validated_data.get("files", []):
            att = _ensure_ok(cmd.add_attachment(observation_id=obs.id, file=f, uploaded_by=request.user, title=f.name))
            created_ids.append(att.id)
        return {"ok": True, "ids": created_ids}


# ======================================================
# FollowUps
# ======================================================
class FollowUpCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=140)
    notes = serializers.CharField(required=False, allow_blank=True)
    due_at = serializers.DateTimeField(required=False, allow_null=True)
    responsible_id = serializers.IntegerField(required=False, allow_null=True)

    def validate(self, attrs):
        validate_followup_payload(
            title=attrs.get("title", ""), status="PENDIENTE",
            due_at=attrs.get("due_at"), completed_at=None
        )
        return attrs

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        request = self.context["request"]
        require_edit_permission(request.user, obs)
        res = cmd.add_followup(
            observation_id=obs.id,
            title=self.validated_data["title"],
            notes=self.validated_data.get("notes", ""),
            due_at=self.validated_data.get("due_at"),
            responsible_id=self.validated_data.get("responsible_id"),
        )
        fup = _ensure_ok(res)
        return fup


class FollowUpCompleteSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        fup: FollowUp = self.context["followup"]
        request = self.context["request"]
        require_edit_permission(request.user, fup.observation)
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        res = cmd.complete_followup(followup_id=fup.id)
        _ensure_ok(res)
        return {"ok": True}


# ======================================================
# Actions
# ======================================================
class ActionCreateSerializer(serializers.Serializer):
    type = serializers.CharField()
    description = serializers.CharField(required=False, allow_blank=True)
    responsible_id = serializers.IntegerField(required=False, allow_null=True)
    due_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate(self, attrs):
        validate_action_payload(
            type=attrs.get("type", ""), compliance="NO_APLICA",
            due_at=attrs.get("due_at"), fulfilled_at=None
        )
        return attrs

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        request = self.context["request"]
        require_edit_permission(request.user, obs)
        res = cmd.add_action(
            observation_id=obs.id,
            type=self.validated_data["type"],
            description=self.validated_data.get("description", ""),
            responsible_id=self.validated_data.get("responsible_id"),
            due_at=self.validated_data.get("due_at"),
        )
        act = _ensure_ok(res)
        return act


class ActionFulfillSerializer(serializers.Serializer):
    compliance = serializers.CharField(default="TOTAL")

    def save(self, **kwargs):
        act: Action = self.context["action"]
        request = self.context["request"]
        require_edit_permission(request.user, act.observation)
        res = cmd.fulfill_action(action_id=act.id, compliance=self.validated_data.get("compliance", "TOTAL"))
        _ensure_ok(res)
        return {"ok": True}


# ======================================================
# Referral
# ======================================================
class ReferralCreateSerializer(serializers.Serializer):
    type = serializers.CharField()
    target_ct_id = serializers.IntegerField(required=False, allow_null=True)
    target_id = serializers.IntegerField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)

    def save(self, **kwargs):
        obs: Observation = self.context["observation"]
        request = self.context["request"]
        require_edit_permission(request.user, obs)
        ref = _ensure_ok(
            cmd.create_referral(
                observation_id=obs.id,
                type=self.validated_data["type"],
                target_ct_id=self.validated_data.get("target_ct_id"),
                target_id=self.validated_data.get("target_id"),
                notes=self.validated_data.get("notes", ""),
            )
        )
        return ref
