import django_filters as filters
from ..models.domain import ReportDefinition, ReportRun

class ReportDefinitionFilter(filters.FilterSet):
    slug = filters.CharFilter(lookup_expr="icontains")
    kind = filters.CharFilter()
    is_active = filters.BooleanFilter()

    class Meta:
        model = ReportDefinition
        fields = ["slug", "kind", "is_active"]

class ReportRunFilter(filters.FilterSet):
    status = filters.CharFilter()
    report = filters.NumberFilter(field_name="report_id")

    class Meta:
        model = ReportRun
        fields = ["status", "report"]
