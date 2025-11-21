from rest_framework import serializers
from ..models.domain import ReportDefinition, ReportRun, ReportDelivery, ReportSubscription

class ReportDefinitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportDefinition
        fields = "__all__"

class ReportRunSerializer(serializers.ModelSerializer):
    report_name = serializers.CharField(source="report.name", read_only=True)
    class Meta:
        model = ReportRun
        fields = "__all__"

class ReportDeliverySerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportDelivery
        fields = "__all__"

class ReportSubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportSubscription
        fields = "__all__"
