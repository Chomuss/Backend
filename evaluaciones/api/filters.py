from __future__ import annotations

import django_filters
from django.db.models import Q
from decimal import Decimal

from ..models.domain import Evaluation, EvaluationGrade, PeriodClosure


# ---------------------------
# Helpers
# ---------------------------
def _bool(v: str | None):
    if v is None:
        return None
    return str(v).strip().lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


# ---------------------------
# Evaluation
# ---------------------------
class EvaluationFilter(django_filters.FilterSet):
    course_subject = django_filters.NumberFilter(field_name="course_subject_id")
    period_key = django_filters.CharFilter(method="filter_period_key") 
    type = django_filters.CharFilter(field_name="type")
    date_from = django_filters.DateFilter(field_name="date", lookup_expr="gte")
    date_to = django_filters.DateFilter(field_name="date", lookup_expr="lte")
    published = django_filters.BooleanFilter(field_name="is_published")
    locked = django_filters.BooleanFilter(field_name="is_locked")
    search = django_filters.CharFilter(method="filter_search")

    class Meta:
        model = Evaluation
        fields = [
            "course_subject",
            "period_key",
            "type",
            "date_from",
            "date_to",
            "published",
            "locked",
            "search",
        ]

    def filter_period_key(self, queryset, name, value):
        v = str(value).strip()
        if v.isdigit():
            return queryset.filter(period_id=int(v))
        return queryset.filter(period__name__iexact=v)

    def filter_search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(
            Q(title__icontains=v)
            | Q(notes__icontains=v)
            | Q(course_subject__course__section__icontains=v)
            | Q(course_subject__subject__name__icontains=v)
            | Q(period__name__icontains=v)
        )


# ---------------------------
# EvaluationGrade
# ---------------------------
class EvaluationGradeFilter(django_filters.FilterSet):
    evaluation = django_filters.NumberFilter(field_name="evaluation_id")
    student = django_filters.NumberFilter(field_name="student_id")
    status = django_filters.CharFilter(field_name="status")
    grade_min = django_filters.NumberFilter(method="filter_grade_min")
    grade_max = django_filters.NumberFilter(method="filter_grade_max")
    comment = django_filters.CharFilter(field_name="comment", lookup_expr="icontains")

    class Meta:
        model = EvaluationGrade
        fields = ["evaluation", "student", "status", "grade_min", "grade_max", "comment"]

    def filter_grade_min(self, queryset, name, value):
        try:
            return queryset.filter(grade__gte=Decimal(str(value)))
        except Exception:
            return queryset.none()

    def filter_grade_max(self, queryset, name, value):
        try:
            return queryset.filter(grade__lte=Decimal(str(value)))
        except Exception:
            return queryset.none()


# ---------------------------
# PeriodClosure
# ---------------------------
class PeriodClosureFilter(django_filters.FilterSet):
    course_subject = django_filters.NumberFilter(field_name="course_subject_id")
    period_key = django_filters.CharFilter(method="filter_period_key")
    is_closed = django_filters.BooleanFilter(field_name="is_closed")
    exact_100 = django_filters.BooleanFilter(field_name="weights_exact_100")

    class Meta:
        model = PeriodClosure
        fields = ["course_subject", "period_key", "is_closed", "exact_100"]

    def filter_period_key(self, queryset, name, value):
        v = str(value).strip()
        if v.isdigit():
            return queryset.filter(period_id=int(v))
        return queryset.filter(period__name__iexact=v)
