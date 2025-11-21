from __future__ import annotations

import django_filters
from django.db.models import Q
from django.utils.timezone import now

from academico.models import AcademicPeriod, Course, Student
from ..models import Enrollment, EnrollmentMovement, MovementType, WithdrawalReason


# ======================================================
# Utils
# ======================================================
def _bool(val: str | None):
    if val is None:
        return None
    return str(val).lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


# ======================================================
# FilterSets
# ======================================================
class EnrollmentFilter(django_filters.FilterSet):
    """
    Filtros útiles:
      - q: por nombre/rut del estudiante, label del curso (alias/section), código del período
      - active: solo matrículas activas
      - period: por período (id)
      - date ranges sobre start_date / end_date
    """
    q = django_filters.CharFilter(method="search", label="Búsqueda")
    active = django_filters.BooleanFilter(field_name="is_active")
    period = django_filters.ModelChoiceFilter(field_name="course__period", queryset=AcademicPeriod.objects.all())
    start_from = django_filters.DateFilter(field_name="start_date", lookup_expr="gte")
    start_to = django_filters.DateFilter(field_name="start_date", lookup_expr="lte")
    end_from = django_filters.DateFilter(field_name="end_date", lookup_expr="gte")
    end_to = django_filters.DateFilter(field_name="end_date", lookup_expr="lte")
    course = django_filters.ModelChoiceFilter(queryset=Course.objects.all())
    student = django_filters.ModelChoiceFilter(queryset=Student.objects.all())
    reason = django_filters.ModelChoiceFilter(field_name="withdrawal_reason", queryset=WithdrawalReason.objects.all())

    class Meta:
        model = Enrollment
        fields = [
            "student",
            "course",
            "period",
            "active",
            "reason",
            "start_from",
            "start_to",
            "end_from",
            "end_to",
        ]

    def search(self, queryset, name, value):
        if not value:
            return queryset
        v = value.strip()
        return queryset.filter(
            Q(student__first_name__icontains=v)
            | Q(student__last_name__icontains=v)
            | Q(student__middle_name__icontains=v)
            | Q(student__rut__icontains=v)
            | Q(course__alias__icontains=v)
            | Q(course__section__icontains=v)
            | Q(course__period__name__icontains=v)
        ).distinct()


class EnrollmentMovementFilter(django_filters.FilterSet):
    """
    Filtra movimientos por:
      - tipo (movement_type)
      - rango de fechas (happened_at)
      - actor
      - enrollment
      - curso origen/destino
    """
    movement_type = django_filters.ChoiceFilter(choices=MovementType.choices)
    from_course = django_filters.ModelChoiceFilter(field_name="from_course", queryset=Course.objects.all())
    to_course = django_filters.ModelChoiceFilter(field_name="to_course", queryset=Course.objects.all())
    happened_from = django_filters.DateTimeFilter(field_name="happened_at", lookup_expr="gte")
    happened_to = django_filters.DateTimeFilter(field_name="happened_at", lookup_expr="lte")
    actor = django_filters.NumberFilter(field_name="actor_id")

    class Meta:
        model = EnrollmentMovement
        fields = [
            "enrollment",
            "movement_type",
            "from_course",
            "to_course",
            "actor",
            "happened_from",
            "happened_to",
        ]
