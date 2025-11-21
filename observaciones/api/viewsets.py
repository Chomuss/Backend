from __future__ import annotations

from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import status, viewsets, filters
from rest_framework.decorators import action
from rest_framework.response import Response

from ..models.domain import Observation, FollowUp, Action

from ..selectors import (
    list_observations_for_user,
    get_observation_detail,
)

from ..api.permissions import (
    IsAuthenticatedOrReadOnly,
    ObservationAccessPermission,
)
from ..api.filters import ObservationFilter, FollowUpFilter, ActionFilter
from ..api.serializers import (
    ObservationReadSerializer,
    ObservationCreateSerializer,
    ObservationUpdateSerializer,
    ObservationShareSerializer,
    ObservationReassignSerializer,
    ObservationCloseSerializer,
    ObservationReopenSerializer,
    AttachmentUploadSerializer,
    FollowUpReadSerializer,
    FollowUpCreateSerializer,
    FollowUpCompleteSerializer,
    ActionReadSerializer,
    ActionCreateSerializer,
    ActionFulfillSerializer,
)


from ..schemas import (
        schema_for_observation_viewset,
        schema_for_observation_actions,
        schema_for_followup_viewset,
        schema_for_followup_actions,
        schema_for_action_viewset,
        schema_for_action_actions,
    )


# ======================================================================
# OBSERVACIONES
# ======================================================================

@schema_for_observation_viewset()
class ObservationViewSet(viewsets.ModelViewSet):
    """
    Gestión de Observaciones + Acciones de dominio (share/reassign/close/reopen/upload_attachments).
    - Queryset compuesto con selectors
    - Permisos por objeto con ObservationAccessPermission
    - Búsqueda y ordenación útiles para gestión diaria
    """
    permission_classes = [IsAuthenticatedOrReadOnly, ObservationAccessPermission]
    filterset_class = ObservationFilter
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ("title", "summary", "author__username", "coauthor__username")
    ordering_fields = ("occurred_at", "created_at", "severity", "status")
    ordering = ("-occurred_at", "-id")

    # ---- Serializador por acción ----
    def get_serializer_class(self):
        if self.action == "create":
            return ObservationCreateSerializer
        if self.action in {"update", "partial_update"}:
            return ObservationUpdateSerializer
        if self.action == "share":
            return ObservationShareSerializer
        if self.action == "reassign":
            return ObservationReassignSerializer
        if self.action == "close":
            return ObservationCloseSerializer
        if self.action == "reopen":
            return ObservationReopenSerializer
        if self.action == "upload_attachments":
            return AttachmentUploadSerializer
        return ObservationReadSerializer

    # ---- QuerySet compuesto con selectors (visibilidad + filtros base) ----
    def get_queryset(self):
        params = self.request.query_params
        tag_slugs = params.getlist("tag") or params.getlist("tags") or ()
        search = params.get("search") or params.get("q") or None

        return list_observations_for_user(
            user=self.request.user,
            student=int(params["student"]) if params.get("student") else None,
            period=int(params["period"]) if params.get("period") else None,
            course=int(params["course"]) if params.get("course") else None,
            status=params.get("status"),
            tag_slugs=tag_slugs,
            search=search,
        )

    # ---- retrieve optimizado (detalle con prefetch) ----
    def retrieve(self, request, *args, **kwargs):
        obj = get_observation_detail(pk=kwargs["pk"], for_user=request.user)
        if not obj:
            return Response(status=status.HTTP_404_NOT_FOUND)
        self.check_object_permissions(request, obj)
        ser = ObservationReadSerializer(obj, context={"request": request})
        return Response(ser.data)

    # ---------------- Acciones de dominio ----------------

    @schema_for_observation_actions().get("close", lambda x: x)
    @action(detail=True, methods=["post"], url_path="close")
    def close(self, request, pk=None):
        obs = self.get_object()
        s = ObservationCloseSerializer(data=request.data, context={"observation": obs, "request": request})
        s.is_valid(raise_exception=True)
        return Response(s.save())

    @schema_for_observation_actions().get("reopen", lambda x: x)
    @action(detail=True, methods=["post"], url_path="reopen")
    def reopen(self, request, pk=None):
        obs = self.get_object()
        s = ObservationReopenSerializer(data=request.data, context={"observation": obs, "request": request})
        s.is_valid(raise_exception=True)
        return Response(s.save())

    @schema_for_observation_actions().get("share_with_guardians", lambda x: x)
    @action(detail=True, methods=["post"], url_path="share")
    def share(self, request, pk=None):
        obs = self.get_object()
        s = ObservationShareSerializer(data=request.data, context={"observation": obs, "request": request})
        s.is_valid(raise_exception=True)
        return Response(s.save())

    @schema_for_observation_actions().get("reassign", lambda x: x)
    @action(detail=True, methods=["post"], url_path="reassign")
    def reassign(self, request, pk=None):
        obs = self.get_object()
        s = ObservationReassignSerializer(data=request.data, context={"observation": obs, "request": request})
        s.is_valid(raise_exception=True)
        return Response(s.save())

    @schema_for_observation_actions().get("upload_attachments", lambda x: x)
    @action(detail=True, methods=["post"], url_path="attachments/upload")
    def upload_attachments(self, request, pk=None):
        obs = self.get_object()
        s = AttachmentUploadSerializer(data=request.data, context={"observation": obs, "request": request})
        s.is_valid(raise_exception=True)
        out = s.save()
        return Response(out, status=status.HTTP_201_CREATED)


# ======================================================================
# FOLLOWUPS
# ======================================================================

@schema_for_followup_viewset()
class FollowUpViewSet(viewsets.ModelViewSet):
    """
    Seguimientos de Observación.
    La creación requiere `observation_id` en el payload.
    """
    permission_classes = [IsAuthenticatedOrReadOnly, ObservationAccessPermission]
    filterset_class = FollowUpFilter
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ("title", "notes")
    ordering_fields = ("due_at", "created_at", "status")
    ordering = ("-created_at", "-id")

    def get_queryset(self):
        base_qs = self.request.query_params
        obs_qs = list_observations_for_user(
            user=self.request.user,
            student=int(base_qs["student"]) if base_qs.get("student") else None,
            period=int(base_qs["period"]) if base_qs.get("period") else None,
            course=int(base_qs["course"]) if base_qs.get("course") else None,
            status=base_qs.get("status"),
        ).values_list("id", flat=True)
        return FollowUp.objects.filter(observation_id__in=list(obs_qs)).select_related("observation", "responsible")

    def get_serializer_class(self):
        if self.action == "create":
            return FollowUpCreateSerializer
        if self.action == "complete":
            return FollowUpCompleteSerializer
        return FollowUpReadSerializer

    def perform_create(self, serializer):
        """
        Espera en el body: { "observation_id": <int>, ...campos del seguimiento... }
        Se validan permisos a nivel de Observación padre.
        """
        obs_id = self.request.data.get("observation_id") or self.request.data.get("observation")
        obs = get_object_or_404(Observation, pk=obs_id)
        self.check_object_permissions(self.request, obs)
        obj = serializer.save(context={"observation": obs, "request": self.request})
        self.instance = obj

    @schema_for_followup_actions().get("set_status", lambda x: x)
    @action(detail=True, methods=["post"], url_path="complete")
    def complete(self, request, pk=None):
        fup = self.get_object()
        s = FollowUpCompleteSerializer(data=request.data, context={"followup": fup, "request": request})
        s.is_valid(raise_exception=True)
        return Response(s.save())


# ======================================================================
# ACTIONS (compromisos)
# ======================================================================

@schema_for_action_viewset()
class ActionViewSet(viewsets.ModelViewSet):
    """
    Acciones/compromisos asociados a Observaciones.
    La creación requiere `observation_id` en el payload.
    """
    permission_classes = [IsAuthenticatedOrReadOnly, ObservationAccessPermission]
    filterset_class = ActionFilter
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ("description",)
    ordering_fields = ("due_at", "created_at", "type")
    ordering = ("-created_at", "-id")

    def get_queryset(self):
        base_qs = self.request.query_params
        obs_qs = list_observations_for_user(
            user=self.request.user,
            student=int(base_qs["student"]) if base_qs.get("student") else None,
            period=int(base_qs["period"]) if base_qs.get("period") else None,
            course=int(base_qs["course"]) if base_qs.get("course") else None,
            status=base_qs.get("status"),
        ).values_list("id", flat=True)
        return Action.objects.filter(observation_id__in=list(obs_qs)).select_related("observation", "responsible")

    def get_serializer_class(self):
        if self.action == "create":
            return ActionCreateSerializer
        if self.action == "fulfill":
            return ActionFulfillSerializer
        return ActionReadSerializer

    def perform_create(self, serializer):
        """
        Espera en el body: { "observation_id": <int>, ...campos de la acción... }
        Se validan permisos a nivel de Observación padre.
        """
        obs_id = self.request.data.get("observation_id") or self.request.data.get("observation")
        obs = get_object_or_404(Observation, pk=obs_id)
        self.check_object_permissions(self.request, obs)
        obj = serializer.save(context={"observation": obs, "request": self.request})
        self.instance = obj

    @schema_for_action_actions().get("set_compliance", lambda x: x)
    @action(detail=True, methods=["post"], url_path="fulfill")
    def fulfill(self, request, pk=None):
        act = self.get_object()
        s = ActionFulfillSerializer(data=request.data, context={"action": act, "request": request})
        s.is_valid(raise_exception=True)
        return Response(s.save())
