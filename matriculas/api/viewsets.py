from __future__ import annotations

from typing import Any
from tempfile import NamedTemporaryFile

from django.db import models, transaction
from django.utils.timezone import now
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from academico.models import Course
from ..models.domain import Enrollment, EnrollmentMovement, WithdrawalReason
from ..policies import (
    can_manage_enrollment,
    get_policy,
    is_guardian,
    is_staffish,
    is_teacher,
    is_teacher_of_course,
)
from ..services import commands as cmd
from ..tasks import (
    export,
    importer,
    reconcile,
)
from ..management.import_enrollments import process_enrollments_csv
from .filters import EnrollmentFilter, EnrollmentMovementFilter
from .permissions import (
    EnrollmentAccessPermission,
    EnrollmentManagePermission,
    HasAnyDjangoPerm,
)
from .serializers import (
    BulkEndByCourseActionSerializer,
    BulkEnrollActionSerializer,
    ClosePeriodEnrollmentsActionSerializer,
    EnrollActionSerializer,
    EndEnrollmentActionSerializer,
    EnrollmentMovementSerializer,
    EnrollmentReadSerializer,
    EnrollmentWriteSerializer,
    WithdrawalReasonSerializer,
    TransferEnrollmentActionSerializer,
)
from .throttles import (
    BulkThrottle,
    ClosePeriodThrottle,
    EndThrottle,
    EnrollThrottle,
    TransferThrottle,
)
from ..schemas import (
    schema_bulk_enroll,
    schema_bulk_end,
    schema_reconcile_enrollments,
    schema_import_enrollments,
    schema_export_enrollments,
)

# =====================================================
# Base con multi-serializer por acción
# =====================================================
class SmartModelViewSet(viewsets.ModelViewSet):
    serializer_action_classes: dict[str, Any] = {}

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())


# =====================================================
# Enrollment
# =====================================================
class EnrollmentViewSet(SmartModelViewSet):
    """
    Gestión de matrículas.
    - Listado filtrado por rol/política.
    - Acciones: enroll, end, transfer, bulk_enroll, bulk_end_by_course, close_period.
    - Utilidades: import CSV, export CSV, reconcile.
    """

    queryset = Enrollment.objects.select_related(
        "student", "course", "course__period"
    ).all()
    serializer_class = EnrollmentReadSerializer
    serializer_action_classes = {
        "create": EnrollmentWriteSerializer,
        "update": EnrollmentWriteSerializer,
        "partial_update": EnrollmentWriteSerializer,
    }
    filterset_class = EnrollmentFilter
    search_fields = (
        "student__first_name",
        "student__last_name",
        "student__middle_name",
        "student__rut",
        "course__alias",
        "course__section",
        "course__period__name",
    )
    ordering_fields = ("start_date", "end_date", "is_active", "created_at")
    ordering = ("-start_date",)
    permission_classes = [EnrollmentAccessPermission, HasAnyDjangoPerm]
    required_perms_any = ("matriculas.view",) 

    def get_queryset(self):
        u = self.request.user
        pol = get_policy()
        qs = super().get_queryset()

        if is_staffish(u):
            return qs

        if pol.teacher_can_read and is_teacher(u):
            return qs.filter(
                models.Q(course__homeroom_teacher=u)
                | models.Q(course__course_subjects__teacher=u)
            ).distinct()

        if pol.allow_guardian_read and is_guardian(u):
            return qs.filter(student__guardians=u).distinct()

        return qs.none()

    # ---------------------------
    # Acciones de negocio
    # ---------------------------
    @schema_bulk_enroll()
    @action(
        detail=False,
        methods=["post"],
        url_path="enroll",
        permission_classes=[EnrollmentManagePermission, HasAnyDjangoPerm],
        throttle_classes=[EnrollThrottle],
    )
    @transaction.atomic
    def enroll_action(self, request):
        """
        Matricular estudiante en curso.
        Body: { student_id, course_id, start_date?, notes? }
        """
        s = EnrollActionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        vd = s.validated_data

        u = request.user
        if not is_staffish(u):
            pol = get_policy()
            if not (pol.teacher_can_end and is_teacher(u)):
                return Response({"detail": "No autorizado."}, status=403)
            try:
                course = Course.objects.get(pk=vd["course_id"])
            except Course.DoesNotExist:
                return Response({"detail": "Curso no encontrado."}, status=404)
            if not is_teacher_of_course(u, course):
                return Response({"detail": "Docente no vinculado al curso."}, status=403)

        res = cmd.create_enrollment(
            student=vd["student_id"],
            course=vd["course_id"],
            start_date=vd.get("start_date"),
            actor=u,
            notes=vd.get("notes") or "",
        )
        if not res.ok:
            return Response({"detail": res.detail}, status=400)
        return Response({"ok": True, "enrollment_id": res.id, "detail": res.detail}, status=201)

    @action(
        detail=True,
        methods=["post"],
        url_path="end",
        permission_classes=[EnrollmentManagePermission, HasAnyDjangoPerm],
        throttle_classes=[EndThrottle],
    )
    @transaction.atomic
    def end_action(self, request, pk=None):
        """
        Finaliza una matrícula.
        Body: { end_date?, reason?, notes? }
        """
        enr = self.get_object()
        if not can_manage_enrollment(request.user, enr):
            return Response({"detail": "No autorizado."}, status=403)

        s = EndEnrollmentActionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        vd = s.validated_data

        res = cmd.end_enrollment(
            enrollment=enr.id,
            end_date=vd.get("end_date"),
            reason=vd.get("reason"),
            actor=request.user,
            notes=vd.get("notes") or "",
        )
        if not res.ok:
            return Response({"detail": res.detail}, status=400)
        return Response({"ok": True, "enrollment_id": res.id, "detail": res.detail})

    @action(
        detail=True,
        methods=["post"],
        url_path="transfer",
        permission_classes=[EnrollmentManagePermission, HasAnyDjangoPerm],
        throttle_classes=[TransferThrottle],
    )
    @transaction.atomic
    def transfer_action(self, request, pk=None):
        """
        Traslada la matrícula a otro curso.
        Body: { to_course_id, when?, notes? }
        """
        enr = self.get_object()
        if not can_manage_enrollment(request.user, enr):
            return Response({"detail": "No autorizado."}, status=403)

        s = TransferEnrollmentActionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        vd = s.validated_data

        u = request.user
        if not is_staffish(u):
            pol = get_policy()
            if not (pol.teacher_can_end and is_teacher(u)):
                return Response({"detail": "No autorizado."}, status=403)
            try:
                to_course = Course.objects.get(pk=vd["to_course_id"])
            except Course.DoesNotExist:
                return Response({"detail": "Curso destino no encontrado."}, status=404)
            if not is_teacher_of_course(u, to_course):
                return Response({"detail": "Docente no vinculado al curso destino."}, status=403)

        res = cmd.transfer_enrollment(
            student=enr.student_id,
            from_course=enr.course_id,
            to_course=vd["to_course_id"],
            date=vd.get("when"),
            actor=u,
            notes=vd.get("notes") or "",
        )
        if not res.ok:
            return Response({"detail": res.detail}, status=400)
        payload = {"ok": True, "new_enrollment_id": res.id, "detail": res.detail}
        if res.extra:
            payload.update(res.extra)
        return Response(payload)

    @schema_bulk_enroll()
    @action(
        detail=False,
        methods=["post"],
        url_path="bulk/enroll",
        permission_classes=[EnrollmentManagePermission, HasAnyDjangoPerm],
        throttle_classes=[BulkThrottle],
    )
    @transaction.atomic
    def bulk_enroll_action(self, request):
        """
        Matricula en lote a múltiples estudiantes en un curso.
        Body: { course_id, student_ids:[], start_date?, notes? }
        """
        s = BulkEnrollActionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        vd = s.validated_data

        u = request.user
        if not is_staffish(u):
            pol = get_policy()
            if not (pol.teacher_can_end and is_teacher(u)):
                return Response({"detail": "No autorizado."}, status=403)
            try:
                course = Course.objects.get(pk=vd["course_id"])
            except Course.DoesNotExist:
                return Response({"detail": "Curso no encontrado."}, status=404)
            if not is_teacher_of_course(u, course):
                return Response({"detail": "Docente no vinculado al curso."}, status=403)

        result = cmd.bulk_enroll(
            course=vd["course_id"],
            student_ids=vd["student_ids"],
            start_date=vd.get("start_date"),
            actor=u,
            notes=vd.get("notes") or "",
        )
        status_code = 207 if result.get("errors") else 200
        return Response(result, status=status_code)

    @schema_bulk_end()
    @action(
        detail=False,
        methods=["post"],
        url_path="bulk/end-by-course",
        permission_classes=[EnrollmentManagePermission, HasAnyDjangoPerm],
        throttle_classes=[BulkThrottle],
    )
    @transaction.atomic
    def bulk_end_by_course_action(self, request):
        """
        Finaliza en lote las matrículas activas de un curso.
        Body: { course_id, end_date?, reason?, notes? }
        """
        s = BulkEndByCourseActionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        vd = s.validated_data

        u = request.user
        if not is_staffish(u):
            pol = get_policy()
            if not (pol.teacher_can_end and is_teacher(u)):
                return Response({"detail": "No autorizado."}, status=403)
            try:
                course = Course.objects.get(pk=vd["course_id"])
            except Course.DoesNotExist:
                return Response({"detail": "Curso no encontrado."}, status=404)
            if not is_teacher_of_course(u, course):
                return Response({"detail": "Docente no vinculado al curso."}, status=403)

        result = cmd.bulk_end_by_course(
            course=vd["course_id"],
            end_date=vd.get("end_date"),
            reason=vd.get("reason"),
            actor=u,
            notes=vd.get("notes") or "",
        )
        status_code = 207 if result.get("errors") else 200
        return Response(result, status=status_code)

    @action(
        detail=False,
        methods=["post"],
        url_path="close-period",
        permission_classes=[EnrollmentManagePermission, HasAnyDjangoPerm],
        throttle_classes=[ClosePeriodThrottle],
    )
    @transaction.atomic
    def close_period_action(self, request):
        """
        Cierra (finaliza) todas las matrículas activas de un período.
        Body: { period_id, end_date?, reason?, notes? }
        """
        s = ClosePeriodEnrollmentsActionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        vd = s.validated_data

        if not is_staffish(request.user):
            return Response({"detail": "Solo personal académico puede cerrar período."}, status=403)

        result = cmd.close_period_enrollments(
            period=vd["period_id"],
            end_date=vd.get("end_date"),
            reason=vd.get("reason"),
            actor=request.user,
            notes=vd.get("notes") or "",
        )
        status_code = 207 if result.get("errors") else 200
        return Response(result, status=status_code)

    # ---------------------------
    # Utilidades: import/export/reconcile
    # ---------------------------
    @schema_import_enrollments()
    @action(
        detail=False,
        methods=["post"],
        url_path="import",
        permission_classes=[EnrollmentManagePermission, HasAnyDjangoPerm],
        throttle_classes=[BulkThrottle],
    )
    def import_csv_action(self, request):
        """
        Importar CSV de matrículas.
        Form-data: file=<csv>, dry_run?=true/false, async?=true/false
        """
        f = request.FILES.get("file")
        if not f:
            return Response({"detail": "Falta archivo 'file'."}, status=400)
        dry_run = str(request.data.get("dry_run", "true")).lower() in {"1", "true", "t", "yes", "y", "si", "sí"}
        use_async = str(request.data.get("async", "true")).lower() in {"1", "true", "t", "yes", "y", "si", "sí"}

        with NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
            for chunk in f.chunks():
                tmp.write(chunk)
            tmp_path = tmp.name

        if use_async:
            task = importer.delay(tmp_path, dry_run=dry_run, actor_id=request.user.id)
            return Response({"ok": True, "task_id": task.id, "queued": True})
        report = process_enrollments_csv(tmp_path, dry_run=dry_run, actor=request.user)
        return Response(report)

    @schema_export_enrollments()
    @action(
        detail=False,
        methods=["get"],
        url_path="export",
        permission_classes=[EnrollmentManagePermission, HasAnyDjangoPerm],
        throttle_classes=[BulkThrottle],
    )
    def export_csv_action(self, request):
        """
        Exportar matrículas a CSV.
        Query: period_id?, course_id?, active?, async?=true/false
        """
        period_id = request.query_params.get("period_id")
        course_id = request.query_params.get("course_id")
        active = request.query_params.get("active")
        use_async = str(request.query_params.get("async", "true")).lower() in {"1", "true", "t", "yes", "y", "si", "sí"}

        kw = {
            "period_id": int(period_id) if period_id and str(period_id).isdigit() else None,
            "course_id": int(course_id) if course_id and str(course_id).isdigit() else None,
            "active": (active.lower() in {"1", "true", "t", "yes", "y", "si", "sí"}) if active is not None else None,
        }

        if use_async:
            task = export.delay(**kw)
            return Response({"ok": True, "task_id": task.id, "queued": True})
        res = export.apply(kwargs=kw).get()
        return Response(res)

    @schema_reconcile_enrollments()
    @action(
        detail=False,
        methods=["post"],
        url_path="reconcile",
        permission_classes=[EnrollmentManagePermission, HasAnyDjangoPerm],
        throttle_classes=[ClosePeriodThrottle],
    )
    def reconcile_action(self, request):
        """
        Reconciliar matrículas (detectar/corregir incoherencias).
        Body: { period_id?, fix?=false }
        """
        period_id = request.data.get("period_id")
        fix = str(request.data.get("fix", "false")).lower() in {"1", "true", "t", "yes", "y", "si", "sí"}
        task = reconcile.delay(period_id=int(period_id) if period_id else None, fix=fix, actor_id=request.user.id)
        return Response({"ok": True, "task_id": task.id, "queued": True})


# =====================================================
# Enrollment Movements (histórico)
# =====================================================
class EnrollmentMovementViewSet(SmartModelViewSet):
    """
    Lectura del historial de movimientos de matrícula.
    """
    queryset = EnrollmentMovement.objects.select_related(
        "enrollment",
        "enrollment__student",
        "enrollment__course",
        "enrollment__course__period",
        "from_course",
        "to_course",
        "actor",
    ).all()
    serializer_class = EnrollmentMovementSerializer
    filterset_class = EnrollmentMovementFilter
    search_fields = ("enrollment__student__first_name", "enrollment__student__last_name")
    ordering_fields = ("happened_at", "movement_type")
    ordering = ("-happened_at",)
    permission_classes = [HasAnyDjangoPerm]
    required_perms_any = ("matriculas.view",)

    def get_queryset(self):
        u = self.request.user
        pol = get_policy()
        qs = super().get_queryset()

        if is_staffish(u):
            return qs

        if pol.teacher_can_read and is_teacher(u):
            return qs.filter(
                models.Q(enrollment__course__homeroom_teacher=u)
                | models.Q(enrollment__course__course_subjects__teacher=u)
            ).distinct()

        if pol.allow_guardian_read and is_guardian(u):
            return qs.filter(enrollment__student__guardians=u).distinct()

        return qs.none()


# =====================================================
# Withdrawal Reasons (catálogo)
# =====================================================
class WithdrawalReasonViewSet(SmartModelViewSet):
    """
    Catálogo de causales de retiro. Lectura para staff/docentes;
    escritura reservada a staff.
    """
    queryset = WithdrawalReason.objects.all().order_by("-active", "name")
    serializer_class = WithdrawalReasonSerializer
    search_fields = ("code", "label")
    ordering_fields = ("active", "label")
    ordering = ("-active", "label")
    permission_classes = [HasAnyDjangoPerm]
    required_perms_any = ("matriculas.manage",)

    def get_permissions(self):
        perms = super().get_permissions()
        if self.request.method not in ("GET", "HEAD", "OPTIONS"):
            if not is_staffish(self.request.user):
                from rest_framework.permissions import BasePermission

                class _Deny(BasePermission):
                    def has_permission(self, *args, **kwargs):
                        return False

                perms.append(_Deny())
        return perms
