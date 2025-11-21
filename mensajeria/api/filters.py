from __future__ import annotations

import django_filters
from django.db.models import Q
from django.utils.timezone import now

from ..models.domain import (
    Contact,
    MessageTemplate,
    OutboxMessage,
    InboxMessage,
    BroadcastCampaign,
)


class ContactFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="filter_q")

    class Meta:
        model = Contact
        fields = ["q", "email", "phone", "user"]

    def filter_q(self, qs, name, value):
        if not value:
            return qs
        return qs.filter(Q(name__icontains=value) | Q(email__icontains=value) | Q(phone__icontains=value))


class MessageTemplateFilter(django_filters.FilterSet):
    code = django_filters.CharFilter(lookup_expr="icontains")
    channel = django_filters.CharFilter()
    active = django_filters.BooleanFilter()

    class Meta:
        model = MessageTemplate
        fields = ["code", "channel", "active"]


class OutboxMessageFilter(django_filters.FilterSet):
    channel = django_filters.CharFilter()
    status = django_filters.CharFilter()
    campaign = django_filters.NumberFilter(field_name="campaign_id")
    created_from = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="gte")
    created_to = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="lte")
    to_email = django_filters.CharFilter(method="filter_to_email")
    to_phone = django_filters.CharFilter(method="filter_to_phone")
    search = django_filters.CharFilter(method="filter_search")

    class Meta:
        model = OutboxMessage
        fields = ["channel", "status", "campaign", "to_email", "to_phone"]

    def filter_to_email(self, qs, name, value):
        if not value:
            return qs
        return qs.filter(Q(to_email__iexact=value) | Q(to_contact__email__iexact=value))

    def filter_to_phone(self, qs, name, value):
        if not value:
            return qs
        return qs.filter(Q(to_phone=value) | Q(to_contact__phone=value))

    def filter_search(self, qs, name, value):
        if not value:
            return qs
        return qs.filter(Q(subject__icontains=value) | Q(body__icontains=value))


class InboxMessageFilter(django_filters.FilterSet):
    channel = django_filters.CharFilter()
    since = django_filters.IsoDateTimeFilter(field_name="received_at", lookup_expr="gte")
    search = django_filters.CharFilter(method="filter_search")

    class Meta:
        model = InboxMessage
        fields = ["channel", "since"]

    def filter_search(self, qs, name, value):
        if not value:
            return qs
        return qs.filter(Q(subject__icontains=value) | Q(body__icontains=value) | Q(sender__icontains=value))


class BroadcastCampaignFilter(django_filters.FilterSet):
    channel = django_filters.CharFilter()
    status = django_filters.CharFilter()
    scheduled_only = django_filters.BooleanFilter(method="filter_scheduled_only")

    class Meta:
        model = BroadcastCampaign
        fields = ["channel", "status"]

    def filter_scheduled_only(self, qs, name, value):
        if not value:
            return qs
        return qs.filter(status="SCHEDULED", scheduled_at__gte=now())
