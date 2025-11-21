from __future__ import annotations

import csv
import logging
from io import StringIO
from typing import Iterable, Callable

from django.db import models, transaction
from django.http import HttpResponse, StreamingHttpResponse
from django.utils.http import http_date
from django.utils.timezone import now
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema

from ..models.domain import Evaluation, EvaluationGrade, PeriodClosure

from ..api.filters import EvaluationFilter, EvaluationGradeFilter, PeriodClosureFilter
from ..api.permissions import (
    IsAdminOrReadOnly,
    IsOwnerOrTeacher,
    IsReaderAnyoneWriterAdminOrTeacher,
)
from ..api.throttles import BulkThrottle, ExportThrottle, ClosePeriodThrottle
from ..api.serializers import (
    EvaluationGradeBulkItemSerializer,
    EvaluationGradeBulkResultSerializer,
    EvaluationGradeReadSerializer,
    EvaluationGradeWriteSerializer,
    EvaluationReadSerializer,
    EvaluationWriteSerializer,
    PeriodClosureReadSerializer,
    PeriodClosureWriteSerializer,
)

from ..schemas import (
        schema_eval_publish,
        schema_eval_unpublish,
        schema_eval_lock,
        schema_eval_unlock,
        schema_eval_recompute_avg,
        schema_eval_export_all,
        schema_grades_bulk_upsert,
        schema_closure_close,
        schema_closure_reopen,
    )

logger = logging.getLogger(__name__)


# ======================================
# Helpers permisos: docente asignado
# ======================================
def user_is_teacher_of_course_subject(user, course_subject_id: int) -> bool:
    if not user or not user.is_authenticated:
        return False
    if getattr(user, "is_staff", False) or getattr(user, "is_superuser", False):
        return True
    try:
        from academico.models import TeacherAssignment
    except Exception:
        return getattr(user, "is_staff", False)

    today = now().date()
    return (
        TeacherAssignment.objects.filter(
            teacher=user, course_subject_id=course_subject_id, start_date__lte=today
        )
        .filter(models.Q(end_date__isnull=True) | models.Q(end_date__gte=today))
        .exists()
    )


def user_can_write_evaluation(user, evaluation: Evaluation) -> bool:
    return bool(
        getattr(user, "is_staff", False)
        or getattr(user, "is_superuser", False)
        or user_is_teacher_of_course_subject(user, evaluation.course_subject_id)
    )


# ======================================
# Utilidades comunes
# ======================================
def _csv_stream(
    rows: Iterable,
    header: list[str],
    row_builder: Callable[[object], list[object]],
) -> Iterable[str]:
    """
    Genera un CSV en streaming (con BOM) para respuestas grandes.
    """
    yield "\ufeff" 
    yield ",".join(header) + "\n"
    for r in rows:
        line = ",".join(map(lambda x: str(x).replace("\n", " ").replace("\r", " "), row_builder(r)))
        yield line + "\n"


class SmartModelViewSet(viewsets.ModelViewSet):
    """
    - Multi-serializer por acción
    - Filtros: DjangoFilterBackend + búsqueda + ordenación
    - Añade Last-Modified a respuestas GET/HEAD si el modelo tiene `updated_at`/`created_at`
    """
    serializer_action_classes: dict[str, type] = {}
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())

    @staticmethod
    def _bool(v: str | None):
        if v is None:
            return None
        return v.lower() in {"1", "true", "t", "yes", "y", "si", "sí"}

    def finalize_response(self, request, response, *args, **kwargs):
        if request.method in ("GET", "HEAD") and 200 <= response.status_code < 300:
            try:
                qs = getattr(self, "queryset", None)
                if callable(getattr(self, "get_queryset", None)):
                    qs = self.get_queryset()
                if qs is not None:
                    field = "updated_at" if "updated_at" in [f.name for f in qs.model._meta.fields] else (
                        "created_at" if "created_at" in [f.name for f in qs.model._meta.fields] else None
                    )
                    if field:
                        ts = qs.order_by(f"-{field}").values_list(field, flat=True).first()
                        if ts:
                            response["Last-Modified"] = http_date(ts.timestamp())
            except Exception:
                pass
        return super().finalize_response(request, response, *args, **kwargs)


# ======================================
# Evaluaciones
# ======================================
@extend_schema(tags=["Evaluaciones"])
class EvaluationViewSet(SmartModelViewSet):
    queryset = Evaluation.objects.select_related(
        "course_subject", "course_subject__course", "course_subject__subject", "period"
    ).all()
    permission_classes = [IsReaderAnyoneWriterAdminOrTeacher]
    serializer_class = EvaluationReadSerializer
    serializer_action_classes = {
        "create": EvaluationWriteSerializer,
        "update": EvaluationWriteSerializer,
        "partial_update": EvaluationWriteSerializer,
    }
    filterset_class = EvaluationFilter
    search_fields = (
        "title",
        "notes",
        "course_subject__course__section",
        "course_subject__subject__name",
        "period__name",
    )
    ordering_fields = ("date", "weight", "is_published", "is_locked", "type")
    ordering = ("-date", "title")

    def perform_create(self, serializer):
        cs = serializer.validated_data.get("course_subject")
        if cs and not (
            getattr(self.request.user, "is_staff", False)
            or getattr(self.request.user, "is_superuser", False)
            or user_is_teacher_of_course_subject(self.request.user, cs.id)
        ):
            raise PermissionDenied("No tiene permiso para crear en este Curso–Asignatura.")
        obj = serializer.save()
        logger.info("[EVALUATION] Creada '%s' por %s", obj.title, self.request.user.username)

    def perform_update(self, serializer):
        obj = self.get_object()
        if not user_can_write_evaluation(self.request.user, obj):
            raise PermissionDenied("No tiene permiso para editar esta evaluación.")
        serializer.save()
        logger.info("[EVALUATION] Actualizada '%s' por %s", obj.title, self.request.user.username)

    # -------- Acciones --------
    @schema_eval_publish
    @action(detail=True, methods=["post"], url_path="publish")
    def publish(self, request, pk=None):
        ev = self.get_object()
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso.")
        ev.publish()
        logger.info("[EVALUATION] Publicada %s por %s", ev.id, request.user.username)
        return Response({"status": "published", "id": ev.id})

    @schema_eval_unpublish
    @action(detail=True, methods=["post"], url_path="unpublish")
    def unpublish(self, request, pk=None):
        ev = self.get_object()
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso.")
        ev.unpublish()
        logger.info("[EVALUATION] Ocultada %s por %s", ev.id, request.user.username)
        return Response({"status": "unpublished", "id": ev.id})

    @schema_eval_lock
    @action(detail=True, methods=["post"], url_path="lock")
    def lock(self, request, pk=None):
        ev = self.get_object()
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso.")
        ev.lock()
        logger.info("[EVALUATION] Bloqueada %s por %s", ev.id, request.user.username)
        return Response({"status": "locked", "id": ev.id})

    @schema_eval_unlock
    @action(detail=True, methods=["post"], url_path="unlock")
    def unlock(self, request, pk=None):
        ev = self.get_object()
        if not getattr(request.user, "is_staff", False):
            raise PermissionDenied("Solo administradores pueden desbloquear.")
        ev.unlock()
        logger.info("[EVALUATION] Desbloqueada %s por %s", ev.id, request.user.username)
        return Response({"status": "unlocked", "id": ev.id})

    @schema_eval_recompute_avg
    @action(detail=True, methods=["post"], url_path="recompute-avg")
    def recompute_avg(self, request, pk=None):
        ev = self.get_object()
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso para recalcular promedio.")
        ev.recompute_average_cache()
        return Response({"status": "recomputed", "avg_cache": str(ev.avg_cache)})

    @schema_eval_export_all
    @action(detail=False, methods=["get"], url_path="export-all", throttle_classes=[ExportThrottle])
    def export_all(self, request):
        """
        Exporta evaluaciones de un Curso–Asignatura.
        - CSV con BOM UTF-8.
        - Usa streaming si el dataset es grande.
        """
        cs = request.query_params.get("course_subject")
        if not cs:
            raise ValidationError("Debe indicar ?course_subject=ID")
        qs = self.filter_queryset(self.get_queryset()).filter(course_subject_id=cs).only(
            "id", "title", "date", "weight", "avg_cache"
        )
        header = ["evaluation_id", "title", "date", "weight", "avg_cache"]

        count = qs.count()
        if count > 10_000:
            stream = _csv_stream(
                rows=qs.iterator(chunk_size=2000),
                header=header,
                row_builder=lambda e: [e.id, e.title, e.date, e.weight, e.avg_cache],
            )
            resp = StreamingHttpResponse(stream, content_type="text/csv; charset=utf-8")
            resp["Content-Disposition"] = f'attachment; filename="evaluaciones_curso_{cs}.csv"'
            return resp

        buf = StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(header)
        for e in qs:
            w.writerow([e.id, e.title, e.date, e.weight, e.avg_cache])
        data = "\ufeff" + buf.getvalue()
        resp = HttpResponse(data, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="evaluaciones_curso_{cs}.csv"'
        return resp

    @action(detail=True, methods=["get"], url_path="export-grades", throttle_classes=[ExportThrottle])
    def export_grades(self, request, pk=None):
        """
        Exporta las notas de una evaluación a CSV (con BOM).
        """
        ev = self.get_object()
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso para exportar.")

        rows = (
            EvaluationGrade.objects.filter(evaluation=ev)
            .select_related("student")
            .only("student_id", "grade", "status", "comment")
            .order_by("student_id")
        )
        header = ["evaluation_id", "student_id", "student", "grade", "status", "comment"]

        count = rows.count()
        if count > 20_000:
            stream = _csv_stream(
                rows=rows.iterator(chunk_size=2000),
                header=header,
                row_builder=lambda r: [ev.id, r.student_id, str(r.student), r.grade, r.status, r.comment],
            )
            resp = StreamingHttpResponse(stream, content_type="text/csv; charset=utf-8")
            resp["Content-Disposition"] = f'attachment; filename="notas_evaluacion_{ev.id}.csv"'
            return resp

        buf = StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(header)
        for r in rows:
            w.writerow([ev.id, r.student_id, str(r.student), r.grade, r.status, r.comment])
        data = "\ufeff" + buf.getvalue()
        resp = HttpResponse(data, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="notas_evaluacion_{ev.id}.csv"'
        return resp

    @action(detail=True, methods=["get"], url_path="download-bulk-template")
    def download_bulk_template(self, request, pk=None):
        """
        Entrega plantilla CSV para carga masiva de notas.
        """
        ev = self.get_object()
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso para descargar plantilla.")
        buf = StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["evaluation", "student", "grade", "status", "comment"])
        w.writerow([ev.id, 123, "6.0", "VIG", "opcional"])
        data = "\ufeff" + buf.getvalue()
        resp = HttpResponse(data, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="plantilla_notas_eval_{ev.id}.csv"'
        return resp


# ======================================
# Modificación de pruebas (notas)
# ======================================
@extend_schema(tags=["Evaluaciones / Notas"])
class EvaluationGradeViewSet(SmartModelViewSet):
    queryset = EvaluationGrade.objects.select_related(
        "evaluation",
        "evaluation__course_subject",
        "evaluation__course_subject__course",
        "evaluation__course_subject__subject",
    ).all()
    permission_classes = [IsOwnerOrTeacher]
    serializer_class = EvaluationGradeReadSerializer
    serializer_action_classes = {
        "create": EvaluationGradeWriteSerializer,
        "update": EvaluationGradeWriteSerializer,
        "partial_update": EvaluationGradeWriteSerializer,
        "bulk_upsert": EvaluationGradeBulkItemSerializer,
    }
    filterset_class = EvaluationGradeFilter
    search_fields = ("comment",)
    ordering_fields = ("student", "grade", "status", "created_at")
    ordering = ("student",)

    def _check_perms_for_eval(self, evaluation_id: int):
        try:
            ev = Evaluation.objects.get(id=evaluation_id)
        except Evaluation.DoesNotExist:
            raise NotFound("Evaluación no encontrada.")
        if ev.is_locked:
            raise ValidationError("La evaluación está bloqueada; no se puede modificar.")
        return ev

    @schema_grades_bulk_upsert
    @action(
        detail=False,
        methods=["post"],
        url_path="bulk-upsert",
        throttle_classes=[BulkThrottle],
    )
    @transaction.atomic
    def bulk_upsert(self, request):
        """
        Carga/actualiza notas en lote para **una sola** evaluación.
        """
        if not isinstance(request.data, list) or not request.data:
            raise ValidationError("Debe enviar una lista de notas.")
        first_ser = EvaluationGradeBulkItemSerializer(data=request.data[0])
        first_ser.is_valid(raise_exception=True)
        ev = self._check_perms_for_eval(first_ser.validated_data["evaluation"])
        if not user_can_write_evaluation(request.user, ev):
            raise PermissionDenied("Sin permiso para modificar esta evaluación.")

        ok_ids, errors = [], []
        for idx, payload in enumerate(request.data):
            s = EvaluationGradeBulkItemSerializer(data=payload)
            if not s.is_valid():
                errors.append({"index": idx, "errors": s.errors})
                continue
            vd = s.validated_data
            if vd["evaluation"] != ev.id:
                errors.append(
                    {
                        "index": idx,
                        "errors": {
                            "evaluation": [
                                "Todos los ítems deben pertenecer a la misma evaluación."
                            ]
                        },
                    }
                )
                continue
            if not (1.0 <= float(vd["grade"]) <= 7.0):
                errors.append(
                    {"index": idx, "errors": {"grade": ["Nota fuera de rango (1.0–7.0)."]}}
                )
                continue

            rec, created = EvaluationGrade.objects.get_or_create(
                evaluation_id=vd["evaluation"],
                student_id=vd["student"],
                defaults={
                    "grade": vd["grade"],
                    "status": vd["status"],
                    "comment": vd.get("comment", ""),
                },
            )
            if not created:
                changed = False
                for field in ("grade", "status", "comment"):
                    new_val = vd.get(field)
                    if new_val is not None and getattr(rec, field) != new_val:
                        setattr(rec, field, new_val)
                        changed = True
                if changed:
                    rec.full_clean()
                    rec.save()
            ok_ids.append(rec.id)

        ev.recompute_average_cache()
        logger.info("[GRADES] Bulk-upsert en evaluación %s por %s", ev.id, request.user.username)
        result = EvaluationGradeBulkResultSerializer({"ok_ids": ok_ids, "errors": errors})
        code = status.HTTP_207_MULTI_STATUS if errors else status.HTTP_200_OK
        return Response(result.data, status=code)


# ======================================
# Periodos de cierres
# ======================================
@extend_schema(tags=["Evaluaciones / Cierres"])
class PeriodClosureViewSet(SmartModelViewSet):
    queryset = PeriodClosure.objects.select_related(
        "course_subject", "course_subject__course", "course_subject__subject", "period", "closed_by"
    ).all()
    permission_classes = [IsAdminOrReadOnly]
    serializer_class = PeriodClosureReadSerializer
    serializer_action_classes = {
        "create": PeriodClosureWriteSerializer,
        "update": PeriodClosureWriteSerializer,
        "partial_update": PeriodClosureWriteSerializer,
    }
    filterset_class = PeriodClosureFilter
    search_fields = ("notes", "period__name", "course_subject__subject__name")
    ordering_fields = ("is_closed", "closed_at", "created_at")
    ordering = ("-created_at",)

    @schema_closure_close
    @action(detail=True, methods=["post"], url_path="close", throttle_classes=[ClosePeriodThrottle])
    @transaction.atomic
    def close(self, request, pk=None):
        obj = self.get_object()
        if not getattr(request.user, "is_staff", False):
            raise PermissionDenied("Solo administradores pueden cerrar periodos.")
        if obj.is_closed:
            return Response({"detail": "El periodo ya está cerrado."}, status=status.HTTP_200_OK)
        obj.close(by_user=request.user, notes=request.data.get("notes", ""))
        logger.info("[PERIOD] Cerrado %s por %s", obj.id, request.user.username)
        return Response(
            {
                "status": "closed",
                "weights_sum_snapshot": str(obj.weights_sum_snapshot or "0.0"),
                "weights_exact_100": obj.weights_exact_100,
                "closed_at": obj.closed_at,
            }
        )

    @schema_closure_reopen
    @action(detail=True, methods=["post"], url_path="reopen", throttle_classes=[ClosePeriodThrottle])
    @transaction.atomic
    def reopen(self, request, pk=None):
        obj = self.get_object()
        if not getattr(request.user, "is_staff", False):
            raise PermissionDenied("Solo administradores pueden reabrir un cierre.")
        if not obj.is_closed:
            return Response({"detail": "El cierre ya está abierto."}, status=status.HTTP_200_OK)
        obj.reopen(by_user=request.user, notes=request.data.get("notes", ""))
        logger.info("[PERIOD] Reabierto %s por %s", obj.id, request.user.username)
        return Response({"status": "reopened"})
