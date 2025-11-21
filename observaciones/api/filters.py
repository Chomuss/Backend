from __future__ import annotations

import django_filters
from django.db.models import Q

from ..models.domain import Observation, FollowUp, Action, Referral, RiskSnapshot


# ======================================================
# Observations
# ======================================================
class ObservationFilter(django_filters.FilterSet):
    student = django_filters.NumberFilter(field_name="student_id")
    period = django_filters.NumberFilter(field_name="period_id")
    course = django_filters.NumberFilter(field_name="course_id")

    status = django_filters.CharFilter(field_name="status")
    type = django_filters.CharFilter(field_name="type")
    severity = django_filters.CharFilter(field_name="severity")
    visibility_scope = django_filters.CharFilter(field_name="visibility_scope")

    sensitive = django_filters.BooleanFilter(field_name="sensitive")
    shared_with_guardians = django_filters.BooleanFilter(field_name="shared_with_guardians")

    author = django_filters.NumberFilter(field_name="author_id")
    coauthor = django_filters.NumberFilter(field_name="coauthor_id")
    assigned_to = django_filters.NumberFilter(field_name="assigned_to_id")

    occurred_from = django_filters.DateTimeFilter(field_name="occurred_at", lookup_expr="gte")
    occurred_to = django_filters.DateTimeFilter(field_name="occurred_at", lookup_expr="lte")
    created_from = django_filters.DateTimeFilter(field_name="created_at", lookup_expr="gte")
    created_to = django_filters.DateTimeFilter(field_name="created_at", lookup_expr="lte")

    tag = django_filters.CharFilter(method="filter_tag")     
    tags = django_filters.CharFilter(method="filter_tags_multi")  

    q = django_filters.CharFilter(method="filter_q")

    class Meta:
        model = Observation
        fields = []

    def filter_tag(self, qs, name, value):
        if not value:
            return qs
        return qs.filter(tags__slug=value)

    def filter_tags_multi(self, qs, name, value):
        if not value:
            return qs
        slugs = [s.strip() for s in str(value).split(",") if s.strip()]
        if not slugs:
            return qs
        return qs.filter(tags__slug__in=slugs).distinct()

    def filter_q(self, qs, name, value):
        if not value:
            return qs
        v = str(value).strip()
        return qs.filter(Q(title__icontains=v) | Q(summary__icontains=v) | Q(author__username__icontains=v)).distinct()


# ======================================================
# FollowUps
# ======================================================
class FollowUpFilter(django_filters.FilterSet):
    observation = django_filters.NumberFilter(field_name="observation_id")
    status = django_filters.CharFilter(field_name="status")
    responsible = django_filters.NumberFilter(field_name="responsible_id")
    due_from = django_filters.DateTimeFilter(field_name="due_at", lookup_expr="gte")
    due_to = django_filters.DateTimeFilter(field_name="due_at", lookup_expr="lte")
    overdue = django_filters.BooleanFilter(method="filter_overdue")

    class Meta:
        model = FollowUp
        fields = []

    def filter_overdue(self, qs, name, value):
        if value is True:
            return qs.filter(status="PENDIENTE").exclude(due_at__isnull=True).filter(due_at__lt=self.request._request.utcnow() if hasattr(self.request._request, "utcnow") else None)  # fallback
        return qs


# ======================================================
# Actions
# ======================================================
class ActionFilter(django_filters.FilterSet):
    observation = django_filters.NumberFilter(field_name="observation_id")
    type = django_filters.CharFilter(field_name="type")
    compliance = django_filters.CharFilter(field_name="compliance")
    responsible = django_filters.NumberFilter(field_name="responsible_id")
    due_from = django_filters.DateTimeFilter(field_name="due_at", lookup_expr="gte")
    due_to = django_filters.DateTimeFilter(field_name="due_at", lookup_expr="lte")
    fulfilled = django_filters.BooleanFilter(method="filter_fulfilled")

    class Meta:
        model = Action
        fields = []

    def filter_fulfilled(self, qs, name, value):
        if value is True:
            return qs.filter(fulfilled_at__isnull=False)
        if value is False:
            return qs.filter(fulfilled_at__isnull=True)
        return qs


# ======================================================
# Referrals
# ======================================================
class ReferralFilter(django_filters.FilterSet):
    observation = django_filters.NumberFilter(field_name="observation_id")
    type = django_filters.CharFilter(field_name="type")

    class Meta:
        model = Referral
        fields = []


# ======================================================
# RiskSnapshot
# ======================================================
class RiskSnapshotFilter(django_filters.FilterSet):
    student = django_filters.NumberFilter(field_name="student_id")
    period = django_filters.NumberFilter(field_name="period_id")
    level = django_filters.CharFilter(field_name="level")

    class Meta:
        model = RiskSnapshot
        fields = []
