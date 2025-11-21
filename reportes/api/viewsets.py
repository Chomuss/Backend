from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from .permissions import IsReportAdmin
from .pagination import SmallResultsSetPagination
from .filters import ReportDefinitionFilter, ReportRunFilter
from .serializers import (
    ReportDefinitionSerializer, ReportRunSerializer, ReportDeliverySerializer, ReportSubscriptionSerializer
)
from ..models.domain import ReportDefinition, ReportRun, ReportDelivery, ReportSubscription
from ..services import commands as cmd

class ReportDefinitionViewSet(viewsets.ModelViewSet):
    queryset = ReportDefinition.objects.all().select_related("created_by")
    serializer_class = ReportDefinitionSerializer
    permission_classes = [IsAuthenticated & IsReportAdmin]
    pagination_class = SmallResultsSetPagination
    filterset_class = ReportDefinitionFilter

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated & IsReportAdmin])
    def runs(self, request, pk=None):
        report = self.get_object()
        params = request.data.get("params") or {}
        run = cmd.enqueue_run(report.id, triggered_by_id=request.user.id, params=params)
        return Response(ReportRunSerializer(run).data, status=status.HTTP_201_CREATED)

class ReportRunViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ReportRun.objects.select_related("report", "triggered_by").all()
    serializer_class = ReportRunSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = SmallResultsSetPagination
    filterset_class = ReportRunFilter

    @action(detail=True, methods=["get"], permission_classes=[IsAuthenticated])
    def download(self, request, pk=None):
        run = self.get_object()
        if run.public_url:
            return Response({"url": run.public_url, "path": run.storage_path})
        url_or_path = cmd.publish_file(run.id, run.storage_path)
        return Response({"url": url_or_path if url_or_path.startswith("http") else "", "path": url_or_path})

class ReportDeliveryViewSet(viewsets.ModelViewSet):
    queryset = ReportDelivery.objects.all()
    serializer_class = ReportDeliverySerializer
    permission_classes = [IsAuthenticated & IsReportAdmin]
    pagination_class = SmallResultsSetPagination

class ReportSubscriptionViewSet(viewsets.ModelViewSet):
    queryset = ReportSubscription.objects.select_related("user", "report").all()
    serializer_class = ReportSubscriptionSerializer
    permission_classes = [IsAuthenticated & IsReportAdmin]
    pagination_class = SmallResultsSetPagination
