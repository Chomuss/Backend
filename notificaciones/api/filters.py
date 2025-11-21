from __future__ import annotations

import django_filters
from django.db.models import Q
from ..models.domain import (
    NotificationTemplate,
    NotificationTopic,
    Subscription,
    ChannelConfig,
    NotificationAttempt,
    Notification
)

class ChannelConfigFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    type = django_filters.CharFilter()
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = ChannelConfig
        fields = ["q", "type", "is_active"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(name__icontains=v) | Q(settings__icontains=v))


class NotificationFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    status = django_filters.CharFilter()
    channel = django_filters.CharFilter(field_name="channel__type")
    priority = django_filters.CharFilter()
    user = django_filters.NumberFilter(field_name="user_id")
    scheduled = django_filters.DateTimeFromToRangeFilter(field_name="scheduled_at")
    created = django_filters.DateTimeFromToRangeFilter(field_name="created_at")

    class Meta:
        model = Notification
        fields = ["q", "status", "channel", "priority", "user", "scheduled", "created"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(
            Q(subject__icontains=v) | Q(to__icontains=v) | Q(metadata__icontains=v)
        )


class NotificationAttemptFilter(django_filters.FilterSet):
    notification = django_filters.NumberFilter(field_name="notification_id")
    channel = django_filters.NumberFilter(field_name="channel_id")
    status = django_filters.CharFilter()
    created = django_filters.DateTimeFromToRangeFilter(field_name="created_at")

    class Meta:
        model = NotificationAttempt
        fields = ["notification", "channel", "status", "created"]

class TemplateFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    channel = django_filters.CharFilter()
    locale = django_filters.CharFilter()
    version = django_filters.NumberFilter()
    is_active = django_filters.BooleanFilter()
    created = django_filters.DateTimeFromToRangeFilter(field_name="created_at")

    class Meta:
        model = NotificationTemplate
        fields = ["q", "channel", "locale", "version", "is_active", "created"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(code__icontains=v) | Q(name__icontains=v) | Q(body__icontains=v))


# --- Topics ---
class TopicFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    default_channel = django_filters.CharFilter()
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = NotificationTopic
        fields = ["q", "default_channel", "is_active"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(slug__icontains=v) | Q(name__icontains=v) | Q(description__icontains=v))


# --- Subscriptions ---
class SubscriptionFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    user = django_filters.NumberFilter(field_name="user_id")
    recipient = django_filters.CharFilter()
    channel = django_filters.CharFilter()
    topic = django_filters.NumberFilter(field_name="topic_id")
    allowed = django_filters.BooleanFilter()
    changed = django_filters.DateTimeFromToRangeFilter(field_name="changed_at")

    class Meta:
        model = Subscription
        fields = ["q", "user", "recipient", "channel", "topic", "allowed", "changed"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(recipient__icontains=v) | Q(user__username__icontains=v))


# --- Endpoints (alias del ya existente ChannelConfigFilter) ---
class EndpointFilter(django_filters.FilterSet):
    """
    Facilidad para que el ViewSet pueda importar 'EndpointFilter'.
    Reusa ChannelConfigFilter de tu archivo.
    """
    q = django_filters.CharFilter(method="search")
    type = django_filters.CharFilter()
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = ChannelConfig
        fields = ["q", "type", "is_active"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(name__icontains=v) | Q(settings__icontains=v))


# --- Attempts (alias compatible con tu modelo NotificationAttempt) ---
class AttemptFilter(django_filters.FilterSet):
    notification = django_filters.NumberFilter(field_name="notification_id")
    status = django_filters.CharFilter()
    provider = django_filters.CharFilter()
    response_code = django_filters.CharFilter()
    created = django_filters.DateTimeFromToRangeFilter(field_name="created_at")

    class Meta:
        model = NotificationAttempt
        fields = ["notification", "status", "provider", "response_code", "created"]