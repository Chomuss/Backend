from __future__ import annotations

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    OpenApiTypes,
    extend_schema,
)
from rest_framework import serializers


# ======================================================
# Serializadores de respuesta (documentación)
# ======================================================
class ImportReportSerializer(serializers.Serializer):
    ok = serializers.BooleanField()
    total = serializers.IntegerField()
    created = serializers.IntegerField()
    ended = serializers.IntegerField()
    transferred = serializers.IntegerField()
    dry_run = serializers.BooleanField()
    errors = serializers.ListField(
        child=serializers.DictField(child=serializers.CharField()), required=False
    )


class ExportReportSerializer(serializers.Serializer):
    ok = serializers.BooleanField()
    file = serializers.CharField()
    count = serializers.IntegerField()


class ReconcileReportSerializer(serializers.Serializer):
    ok = serializers.BooleanField()
    multiples_active = serializers.IntegerField()
    fixed_multiples = serializers.IntegerField()
    invalid_dates = serializers.IntegerField()
    fixed_dates = serializers.IntegerField()
    actives_with_enddate = serializers.IntegerField()
    fixed_actives_with_enddate = serializers.IntegerField()


# ======================================================
# Decoradores utilitarios
# ======================================================
def schema_import_enrollments():
    return extend_schema(
        summary="Importar matrículas desde CSV",
        description=(
            "Importa ENROLL/END/TRANSFER desde archivo CSV. "
            "Cabeceras típicas: action, student_id|student_rut, course_id|course_nk, "
            "to_course_id|to_course_nk, start_date, end_date, notes."
        ),
        request=OpenApiTypes.BINARY, 
        responses={200: ImportReportSerializer},
        examples=[
            OpenApiExample(
                "CSV ejemplo (ENROLL)",
                value="action,student_rut,course_nk,start_date\nENROLL,12.345.678-9,2025|10|B,2025-03-01",
                request_only=True,
            )
        ],
    )


def schema_export_enrollments():
    return extend_schema(
        summary="Exportar matrículas a CSV",
        description="Genera un CSV y retorna la ruta en el servidor.",
        parameters=[
            OpenApiParameter("period_id", OpenApiTypes.INT, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("course_id", OpenApiTypes.INT, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("active", OpenApiTypes.BOOL, OpenApiParameter.QUERY, required=False),
        ],
        responses={200: ExportReportSerializer},
    )


def schema_reconcile_enrollments():
    return extend_schema(
        summary="Reconciliar matrículas",
        description="Detecta y opcionalmente corrige incoherencias (múltiples activas, fechas inválidas, etc.).",
        parameters=[
            OpenApiParameter("period_id", OpenApiTypes.INT, OpenApiParameter.QUERY, required=False),
            OpenApiParameter("fix", OpenApiTypes.BOOL, OpenApiParameter.QUERY, required=False),
        ],
        responses={200: ReconcileReportSerializer},
    )


def schema_bulk_enroll():
    return extend_schema(
        summary="Matrícula masiva (bulk)",
        description="Crea matrículas en lote de estudiantes a un curso.",
        responses={200: OpenApiResponse(response=ImportReportSerializer, description="Resumen de creación")},
    )


def schema_bulk_end():
    return extend_schema(
        summary="Finalización masiva (bulk)",
        description="Finaliza matrículas en lote.",
        responses={200: OpenApiResponse(response=ImportReportSerializer, description="Resumen de término")},
    )


def schema_transfer():
    return extend_schema(
        summary="Traslado de matrícula",
        description="Traslada un estudiante de un curso a otro en una fecha dada.",
        parameters=[
            OpenApiParameter("date", OpenApiTypes.DATE, OpenApiParameter.QUERY, required=False),
        ],
        responses={200: OpenApiResponse(description="OK")},
    )
