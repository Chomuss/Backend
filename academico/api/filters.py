from __future__ import annotations

import django_filters
from django.db.models import Q
from django.utils.timezone import now

from ..models.domain import (
    AcademicCalendarEvent,
    AcademicPeriod,
    Course,
    CourseSubject,
    Subject,
    TeacherAssignment,
)


# ======================================================
# Helpers
# ======================================================
def _bool(v: str | None):
    if v is None:
        return None
    return str(v).lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


# ======================================================
# AcademicPeriod
# ======================================================
class AcademicPeriodFilter(django_filters.FilterSet):
    name = django_filters.CharFilter(lookup_expr="icontains")
    active = django_filters.BooleanFilter(field_name="is_active")

    class Meta:
        model = AcademicPeriod
        fields = ["name", "is_active", "start_date", "end_date"]


# ======================================================
# Subject
# ======================================================
class SubjectFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search", label="Búsqueda")
    code = django_filters.CharFilter(lookup_expr="icontains")
    name = django_filters.CharFilter(lookup_expr="icontains")
    area = django_filters.CharFilter(field_name="area")
    active = django_filters.BooleanFilter(field_name="active")

    class Meta:
        model = Subject
        fields = ["code", "name", "area", "active"]

    def search(self, queryset, name, value):
        if not value:
            return queryset
        v = value.strip()
        return queryset.filter(
            Q(code__icontains=v) | Q(name__icontains=v) | Q(short_name__icontains=v)
        )


# ======================================================
# Course
# ======================================================
class CourseFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    period = django_filters.ModelChoiceFilter(queryset=AcademicPeriod.objects.all())
    period_name = django_filters.CharFilter(field_name="period__name", lookup_expr="icontains")
    grade = django_filters.NumberFilter(field_name="grade")
    section = django_filters.CharFilter(field_name="section", lookup_expr="iexact")
    homeroom_teacher_username = django_filters.CharFilter(
        field_name="homeroom_teacher__username", lookup_expr="icontains"
    )
    active = django_filters.BooleanFilter(field_name="is_active")

    class Meta:
        model = Course
        fields = ["period", "period_name", "grade", "section", "is_active"]

    def search(self, queryset, name, value):
        if not value:
            return queryset
        v = value.strip()
        return queryset.filter(
            Q(alias__icontains=v)
            | Q(section__icontains=v)
            | Q(period__name__icontains=v)
            | Q(homeroom_teacher__first_name__icontains=v)
            | Q(homeroom_teacher__last_name__icontains=v)
        )


# ======================================================
# CourseSubject
# ======================================================
class CourseSubjectFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    period = django_filters.ModelChoiceFilter(
        field_name="course__period",
        queryset=AcademicPeriod.objects.all(),
    )
    period_name = django_filters.CharFilter(
        field_name="course__period__name", lookup_expr="icontains"
    )
    course = django_filters.ModelChoiceFilter(queryset=Course.objects.all())
    subject = django_filters.ModelChoiceFilter(queryset=Subject.objects.all())
    subject_code = django_filters.CharFilter(field_name="subject__code", lookup_expr="icontains")
    subject_name = django_filters.CharFilter(field_name="subject__name", lookup_expr="icontains")
    teacher_username = django_filters.CharFilter(
        field_name="teacher__username", lookup_expr="icontains"
    )
    active = django_filters.BooleanFilter(field_name="active")

    class Meta:
        model = CourseSubject
        fields = [
            "course",
            "subject",
            "period",
            "period_name",
            "subject_code",
            "subject_name",
            "teacher_username",
            "active",
        ]

    def search(self, queryset, name, value):
        if not value:
            return queryset
        v = value.strip()
        return queryset.filter(
            Q(course__alias__icontains=v)
            | Q(course__section__icontains=v)
            | Q(subject__name__icontains=v)
            | Q(subject__code__icontains=v)
            | Q(teacher__first_name__icontains=v)
            | Q(teacher__last_name__icontains=v)
        )


# ======================================================
# TeacherAssignment
# ======================================================
class TeacherAssignmentFilter(django_filters.FilterSet):
    teacher = django_filters.CharFilter(field_name="teacher__username", lookup_expr="icontains")
    role = django_filters.CharFilter(field_name="role")
    active_today = django_filters.BooleanFilter(method="filter_active_today", label="Activo hoy")

    class Meta:
        model = TeacherAssignment
        fields = ["teacher", "role", "active_today"]

    def filter_active_today(self, queryset, name, value):
        today = now().date()
        if _bool(str(value)):
            return queryset.filter(start_date__lte=today).filter(
                Q(end_date__isnull=True) | Q(end_date__gte=today)
            )
        return queryset


# ======================================================
# AcademicCalendarEvent
# ======================================================
class AcademicCalendarEventFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search", label="Búsqueda")
    period = django_filters.ModelChoiceFilter(queryset=AcademicPeriod.objects.all())
    period_name = django_filters.CharFilter(field_name="period__name", lookup_expr="icontains")
    event_type = django_filters.CharFilter(field_name="event_type")
    start_after = django_filters.DateTimeFilter(field_name="start", lookup_expr="gte")
    start_before = django_filters.DateTimeFilter(field_name="start", lookup_expr="lte")
    end_before = django_filters.DateTimeFilter(field_name="end", lookup_expr="lte")
    end_after = django_filters.DateTimeFilter(field_name="end", lookup_expr="gte")

    class Meta:
        model = AcademicCalendarEvent
        fields = [
            "period",
            "period_name",
            "event_type",
            "start_after",
            "start_before",
            "end_after",
            "end_before",
        ]

    def search(self, queryset, name, value):
        if not value:
            return queryset
        v = value.strip()
        return queryset.filter(
            Q(title__icontains=v) | Q(location__icontains=v) | Q(notes__icontains=v)
        )
