from __future__ import annotations

import django_filters
from django.db.models import Q
from django.utils.timezone import localdate

from ..models.domain import (
    AttendanceJustification,
    AttendanceRecord,
    AttendanceSession,
    AttendanceStatus,
    JustificationCategory,
    JustificationStatus,
)
from academico.models import AcademicPeriod, CourseSubject


# ======================================================
# Helpers
# ======================================================
def _bool(v: str | None):
    if v is None:
        return None
    return str(v).lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


# ======================================================
# Filtros de Sesión
# ======================================================
class AttendanceSessionFilter(django_filters.FilterSet):
    period = django_filters.ModelChoiceFilter(queryset=AcademicPeriod.objects.all())
    course_subject = django_filters.ModelChoiceFilter(queryset=CourseSubject.objects.all())
    date = django_filters.DateFromToRangeFilter(field_name="date")
    is_closed = django_filters.BooleanFilter(field_name="is_closed")
    block_code = django_filters.CharFilter(field_name="block_code", lookup_expr="iexact")
    subject_name = django_filters.CharFilter(field_name="course_subject__subject__name", lookup_expr="icontains")
    course_label = django_filters.CharFilter(method="filter_course_label")

    class Meta:
        model = AttendanceSession
        fields = ["period", "course_subject", "date", "is_closed", "block_code", "subject_name"]

    def filter_course_label(self, queryset, name, value):
        """
        Permite buscar por alias/sección del curso (course.label ~ alias + sección).
        """
        if not value:
            return queryset
        return queryset.filter(
            Q(course_subject__course__alias__icontains=value)
            | Q(course_subject__course__section__icontains=value)
            | Q(course_subject__course__period__name__icontains=value)
        )


# ======================================================
# Filtros de Registros
# ======================================================
class AttendanceRecordFilter(django_filters.FilterSet):
    session = django_filters.ModelChoiceFilter(queryset=AttendanceSession.objects.all())
    course_subject = django_filters.ModelChoiceFilter(field_name="session__course_subject", queryset=CourseSubject.objects.all())
    period = django_filters.ModelChoiceFilter(field_name="session__period", queryset=AcademicPeriod.objects.all())
    date = django_filters.DateFromToRangeFilter(field_name="session__date")
    status = django_filters.MultipleChoiceFilter(choices=AttendanceStatus.choices)
    student = django_filters.NumberFilter(field_name="student_id")
    student_name = django_filters.CharFilter(method="filter_student_name")

    class Meta:
        model = AttendanceRecord
        fields = ["session", "course_subject", "period", "date", "status", "student"]

    def filter_student_name(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(
            Q(student__first_name__icontains=value)
            | Q(student__last_name__icontains=value)
            | Q(student__middle_name__icontains=value)
            | Q(student__rut__icontains=value)
        )


# ======================================================
# Filtros de Justificaciones
# ======================================================
class AttendanceJustificationFilter(django_filters.FilterSet):
    student = django_filters.NumberFilter(field_name="student_id")
    session = django_filters.ModelChoiceFilter(queryset=AttendanceSession.objects.all())
    period = django_filters.ModelChoiceFilter(field_name="session__period", queryset=AcademicPeriod.objects.all())
    date = django_filters.DateFromToRangeFilter(field_name="date")
    category = django_filters.MultipleChoiceFilter(choices=JustificationCategory.choices)
    status = django_filters.MultipleChoiceFilter(choices=JustificationStatus.choices)
    submitted_by = django_filters.NumberFilter(field_name="submitted_by_id")

    class Meta:
        model = AttendanceJustification
        fields = ["student", "session", "period", "date", "category", "status", "submitted_by"]
