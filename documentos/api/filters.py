from __future__ import annotations

import django_filters
from django.db.models import Q

from ..models.domain import DocumentTemplate, Folder, Document, DocumentVersion, StorageAsset


class TemplateFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    engine = django_filters.CharFilter(field_name="engine")

    class Meta:
        model = DocumentTemplate
        fields = ["q", "engine"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(slug__icontains=v) | Q(name__icontains=v) | Q(body__icontains=v))


class FolderFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    parent = django_filters.NumberFilter(field_name="parent_id")

    class Meta:
        model = Folder
        fields = ["q", "parent"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(name__icontains=v) | Q(path__icontains=v))


class DocumentFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    template = django_filters.NumberFilter(field_name="template_id")
    folder = django_filters.NumberFilter(field_name="folder_id")
    author = django_filters.NumberFilter(field_name="author_id")
    status = django_filters.CharFilter(field_name="status")
    created = django_filters.DateFromToRangeFilter(field_name="created_at")

    class Meta:
        model = Document
        fields = ["q", "template", "folder", "author", "status", "created"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(Q(title__icontains=v) | Q(context__icontains=v))


class VersionFilter(django_filters.FilterSet):
    document = django_filters.NumberFilter(field_name="document_id")

    class Meta:
        model = DocumentVersion
        fields = ["document"]


class AssetFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search")
    tag = django_filters.CharFilter(field_name="tag")
    uploader = django_filters.NumberFilter(field_name="uploaded_by_id")

    class Meta:
        model = StorageAsset
        fields = ["q", "tag", "uploader"]

    def search(self, queryset, name, value):
        v = (value or "").strip()
        if not v:
            return queryset
        return queryset.filter(
            Q(code__icontains=v) | Q(name__icontains=v) | Q(file__icontains=v)
        )
