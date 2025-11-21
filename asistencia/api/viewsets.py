from __future__ import annotations

from typing import Any

from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from ..models.domain import (
    AttendanceJustification,
    AttendanceRecord,
    AttendanceSession,
    AttendanceSummary,
)
from ..policies import (
    can_edit_record,
    can_edit_session,
    can_view_session,
)
from ..services import commands as cmd
from .filters import (
    AttendanceJustificationFilter,
    AttendanceRecordFilter,
    AttendanceSessionFilter,
)
from .permissions import AttendanceAccessPermission, HasAttendanceScope
from .serializers import (
    AttendanceJustificationSerializer,
    AttendanceRecordSerializer,
    AttendanceSessionReadSerializer,
    AttendanceSessionWriteSerializer,
    BulkUpsertAttendanceSerializer,
    CloseSessionActionSerializer,
    CreateJustificationSerializer,
    DecideJustificationSerializer,
    OpenSessionActionSerializer,
)
from .throttles import BulkThrottle, CloseSessionThrottle

from drf_spectacular.utils import extend_schema
from ..schemas import (
    schema_open_session,
    schema_close_session,
    schema_bulk_upsert_records,
    schema_apply_justification,
    schema_create_justification,
    schema_decide_justification,
)


# =====================================================
# Base con multi-serializer por acción
# =====================================================
class SmartModelViewSet(viewsets.ModelViewSet):
    serializer_action_classes: dict[str, Any] = {}

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())


# =====================================================
# AttendanceSession
# =====================================================
class AttendanceSessionViewSet(SmartModelViewSet):
    """
    Gestión de sesiones de asistencia.
    Acciones: open (colección), close (detalle), records (detalle).
    """
    queryset = AttendanceSession.objects.select_related(
        "period",
        "course_subject",
        "course_subject__course",
        "course_subject__subject",
        "taken_by",
    ).all()
    filterset_class = AttendanceSessionFilter
    serializer_class = AttendanceSessionReadSerializer
    serializer_action_classes = {
        "create": AttendanceSessionWriteSerializer,
        "update": AttendanceSessionWriteSerializer,
        "partial_update": AttendanceSessionWriteSerializer,
        "open": OpenSessionActionSerializer,
        "close": CloseSessionActionSerializer,
    }
    permission_classes = [HasAttendanceScope, AttendanceAccessPermission]
    required_scopes_any_read = ("asistencia.view",)
    required_scopes_any_write = ("asistencia.manage",)
    search_fields = (
        "course_subject__course__section",
        "course_subject__subject__name",
        "block_code",
        "notes",
    )
    ordering_fields = (
        "date",
        "course_subject__course__grade",
        "course_subject__course__section",
        "is_closed",
    )
    ordering = ("-date",)

    @schema_open_session()
    @action(detail=False, methods=["post"], url_path="open")
    @transaction.atomic
    def open(self, request):
        """
        Abre (crea) una sesión de asistencia usando validación de negocio.
        """
        s = OpenSessionActionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        vd = s.validated_data

        res = cmd.open_session(
            period_id=vd["period_id"],
            course_subject_id=vd["course_subject_id"],
            date=vd["date"],
            block_code=vd.get("block_code") or "",
            start_time=vd.get("start_time"),
            end_time=vd.get("end_time"),
            planned_students=vd.get("planned_students", 0),
            notes=vd.get("notes", ""),
            actor=request.user,
        )
        if not res.ok:
            raise ValidationError(res.detail)

        session = AttendanceSession.objects.get(pk=res.id)
        if not can_view_session(request.user, session):
            return Response({"ok": True, "id": res.id, "detail": res.detail}, status=201)

        ser = AttendanceSessionReadSerializer(session, context={"request": request})
        return Response(ser.data, status=201)

    @schema_close_session()
    @action(detail=True, methods=["post"], url_path="close", throttle_classes=[CloseSessionThrottle])
    @transaction.atomic
    def close(self, request, pk=None):
        session = self.get_object()
        if not can_edit_session(request.user, session):
            raise PermissionDenied("No tiene permiso para cerrar esta sesión.")
        if session.is_closed:
            return Response({"detail": "La sesión ya está cerrada."}, status=200)

        res = cmd.close_session(session_id=session.id, actor=request.user)
        if not res.ok:
            raise ValidationError(res.detail)
        session.refresh_from_db()
        ser = AttendanceSessionReadSerializer(session, context={"request": request})
        return Response(ser.data)

    @action(detail=True, methods=["get"], url_path="records")
    def records(self, request, pk=None):
        """
        Lista los registros de asistencia de la sesión.
        """
        session = self.get_object()
        if not can_view_session(request.user, session):
            raise PermissionDenied("No autorizado.")
        qs = (
            AttendanceRecord.objects.select_related("justification")
            .filter(session=session)
            .order_by("student_id")
        )
        ser = AttendanceRecordSerializer(qs, many=True, context={"request": request})
        return Response(ser.data)


# =====================================================
# AttendanceRecord
# =====================================================
class AttendanceRecordViewSet(SmartModelViewSet):
    """
    Gestión de registros de asistencia.
    Acciones: bulk_upsert (colección), apply_justification (detalle).
    """
    queryset = AttendanceRecord.objects.select_related(
        "session",
        "session__period",
        "session__course_subject",
        "session__course_subject__course",
        "session__course_subject__subject",
        "justification",
    ).all()
    filterset_class = AttendanceRecordFilter
    serializer_class = AttendanceRecordSerializer
    serializer_action_classes = {
        "bulk_upsert": BulkUpsertAttendanceSerializer,
    }
    permission_classes = [HasAttendanceScope, AttendanceAccessPermission]
    required_scopes_any_read = ("asistencia.view",)
    required_scopes_any_write = ("asistencia.manage",)
    search_fields = ("notes",)
    ordering_fields = ("status", "student", "created_at", "updated_at")
    ordering = ("student",)

    def perform_create(self, serializer):
        session = serializer.validated_data.get("session")
        if not session:
            raise ValidationError("Debe indicar 'session'.")
        if not can_edit_session(self.request.user, session):
            raise PermissionDenied("No tiene permiso para modificar esta sesión.")
        serializer.save()

    def perform_update(self, serializer):
        instance = self.get_object()
        if not can_edit_record(self.request.user, instance):
            raise PermissionDenied("No tiene permiso para modificar este registro.")
        serializer.save()

    @schema_bulk_upsert_records()
    @action(detail=False, methods=["post"], url_path="bulk-upsert", throttle_classes=[BulkThrottle])
    @transaction.atomic
    def bulk_upsert(self, request):
        """
        Upsert masivo de registros de asistencia en una misma sesión.
        """
        s = BulkUpsertAttendanceSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        vd = s.validated_data

        # Autorización por sesión:
        try:
            session = AttendanceSession.objects.get(pk=vd["session_id"])
        except AttendanceSession.DoesNotExist:
            raise NotFound("Sesión no encontrada.")
        if not can_edit_session(request.user, session):
            raise PermissionDenied("No tiene permiso para modificar esta sesión.")

        result = cmd.bulk_upsert_records(
            session_id=vd["session_id"],
            entries=vd["entries"],
            actor=request.user,
        )
        status_code = status.HTTP_207_MULTI_STATUS if result.get("errors") else status.HTTP_200_OK
        return Response(result, status=status_code)

    @schema_apply_justification()
    @action(detail=True, methods=["post"], url_path="apply-justification")
    @transaction.atomic
    def apply_justification(self, request, pk=None):
        """
        Aplica una justificación aprobada a un registro individual.
        Body: { "justification_id": int }
        """
        record = self.get_object()
        if not can_edit_record(request.user, record):
            raise PermissionDenied("No tiene permiso para modificar este registro.")

        just_id = request.data.get("justification_id")
        if not just_id:
            raise ValidationError("Debe indicar 'justification_id'.")

        res = cmd.apply_justification(
            record_id=record.id, justification_id=just_id, actor=request.user
        )
        if not res.ok:
            raise ValidationError(res.detail)
        record.refresh_from_db()
        ser = AttendanceRecordSerializer(record, context={"request": request})
        return Response(ser.data)


# =====================================================
# AttendanceJustification
# =====================================================
class AttendanceJustificationViewSet(SmartModelViewSet):
    """
    Gestión de justificaciones.
    Acciones: approve / reject / annul (solo staff/gestión).
    """
    queryset = AttendanceJustification.objects.select_related(
        "session", "decided_by", "submitted_by"
    ).all()
    filterset_class = AttendanceJustificationFilter
    serializer_class = AttendanceJustificationSerializer
    serializer_action_classes = {
        "create": CreateJustificationSerializer,
        "update": CreateJustificationSerializer,
        "partial_update": CreateJustificationSerializer,
        "approve": DecideJustificationSerializer,
        "reject": DecideJustificationSerializer,
        "annul": DecideJustificationSerializer,
    }
    permission_classes = [HasAttendanceScope, AttendanceAccessPermission]
    required_scopes_any_read = ("asistencia.view",)
    required_scopes_any_write = ("asistencia.manage",)
    search_fields = ("reason", "decision_notes")
    ordering_fields = ("status", "date", "created_at")
    ordering = ("-created_at",)

    @schema_create_justification()
    @extend_schema(
        request=CreateJustificationSerializer,
        responses={201: AttendanceJustificationSerializer},
    )
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        data = serializer.validated_data
        res = cmd.create_justification(
            student_id=data["student_id"],
            date=data["date"],
            session_id=data.get("session_id"),
            category=data.get("category"),
            reason=data.get("reason") or "",
            evidence=self.request.FILES.get("evidence"),
            submitted_by=self.request.user if self.request.user.is_authenticated else None,
        )
        if not res.ok:
            raise ValidationError(res.detail)

    def perform_update(self, serializer):
        raise ValidationError(
            "La edición de justificaciones se realiza mediante acciones de decisión."
        )

    @schema_decide_justification("approve")
    @action(detail=True, methods=["post"], url_path="approve")
    @transaction.atomic
    def approve(self, request, pk=None):
        res = cmd.decide_justification(
            justification_id=pk,
            decision="approve",
            notes=request.data.get("notes", ""),
            by_user=request.user,
        )
        if not res.ok:
            raise ValidationError(res.detail)
        obj = AttendanceJustification.objects.get(pk=pk)
        ser = AttendanceJustificationSerializer(obj, context={"request": request})
        return Response(ser.data)

    @schema_decide_justification("reject")
    @action(detail=True, methods=["post"], url_path="reject")
    @transaction.atomic
    def reject(self, request, pk=None):
        res = cmd.decide_justification(
            justification_id=pk,
            decision="reject",
            notes=request.data.get("notes", ""),
            by_user=request.user,
        )
        if not res.ok:
            raise ValidationError(res.detail)
        obj = AttendanceJustification.objects.get(pk=pk)
        ser = AttendanceJustificationSerializer(obj, context={"request": request})
        return Response(ser.data)

    @schema_decide_justification("annul")
    @action(detail=True, methods=["post"], url_path="annul")
    @transaction.atomic
    def annul(self, request, pk=None):
        res = cmd.decide_justification(
            justification_id=pk,
            decision="annul",
            notes=request.data.get("notes", ""),
            by_user=request.user,
        )
        if not res.ok:
            raise ValidationError(res.detail)
        obj = AttendanceJustification.objects.get(pk=pk)
        ser = AttendanceJustificationSerializer(obj, context={"request": request})
        return Response(ser.data)


# =====================================================
# (Opcional) Resúmenes: si los expones desde esta app
# =====================================================
class AttendanceSummaryViewSet(SmartModelViewSet):
    """
    Sólo lectura; útil si decides registrar los totales en DB.
    """
    queryset = AttendanceSummary.objects.select_related(
        "student",
        "course_subject",
        "course_subject__course",
        "course_subject__subject",
        "period",
    ).all()
    serializer_class = None
    permission_classes = [HasAttendanceScope]
    required_scopes_any_read = ("asistencia.view",)
    required_scopes_any_write = ("asistencia.manage",)
