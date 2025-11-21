from __future__ import annotations

from typing import Optional

from django.conf import settings
from django.db import models

from .choices import ReportKind, RunStatus, DeliveryChannel, ExportFormat
from .managers import ReportDefinitionQuerySet, ReportRunQuerySet

class ReportDefinition(models.Model):
    slug = models.SlugField(unique=True, max_length=80)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    kind = models.CharField(max_length=12, choices=ReportKind.choices, default=ReportKind.SQL)
    query_sql = models.TextField(blank=True, help_text="Sólo para kind=SQL")
    params_schema = models.JSONField(default=dict, blank=True, help_text="Esquema/ejemplo de parámetros")
    schedule_cron = models.CharField(max_length=120, null=True, blank=True, help_text="Expresión CRON opcional")
    default_format = models.CharField(max_length=8, choices=ExportFormat.choices, default=ExportFormat.CSV)
    is_active = models.BooleanField(default=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reportes_creados")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ReportDefinitionQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["slug"]),
            models.Index(fields=["is_active", "slug"]),
        ]
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.slug})"


class ReportRun(models.Model):
    report = models.ForeignKey(ReportDefinition, on_delete=models.CASCADE, related_name="runs")
    status = models.CharField(max_length=12, choices=RunStatus.choices, default=RunStatus.PENDING)
    params = models.JSONField(default=dict, blank=True)

    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    rows = models.IntegerField(default=0)
    size_bytes = models.BigIntegerField(default=0)

    storage_path = models.CharField(max_length=512, blank=True)
    public_url = models.CharField(max_length=512, blank=True)
    checksum = models.CharField(max_length=64, blank=True)

    error = models.TextField(blank=True)

    triggered_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="report_runs_triggered")

    objects = ReportRunQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["report", "status"]),
            models.Index(fields=["started_at"]),
            models.Index(fields=["finished_at"]),
        ]
        ordering = ["-id"]

    def duration_seconds(self) -> Optional[float]:
        if self.started_at and self.finished_at:
            return (self.finished_at - self.started_at).total_seconds()
        return None

    def recipients_emails(self) -> list[str]:
        emails = set()
        for s in self.report.reportsubscription_set.filter(is_active=True).select_related("user"):
            if getattr(s.user, "email", None):
                emails.add(s.user.email)
        for d in self.report.reportdelivery_set.filter(is_active=True, channel="EMAIL"):
            if d.target:
                emails.add(d.target)
        return sorted(emails)


class ReportDelivery(models.Model):
    report = models.ForeignKey(ReportDefinition, on_delete=models.CASCADE)
    channel = models.CharField(max_length=16, choices=DeliveryChannel.choices, default=DeliveryChannel.EMAIL)
    target = models.CharField(max_length=256, help_text="Email, URL, ruta/bucket según canal")
    options = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        indexes = [models.Index(fields=["report", "channel", "is_active"])]

    def __str__(self) -> str:
        return f"{self.channel} -> {self.target}"


class ReportSubscription(models.Model):
    report = models.ForeignKey(ReportDefinition, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    format = models.CharField(max_length=8, choices=ExportFormat.choices, default=ExportFormat.CSV)
    schedule_cron = models.CharField(max_length=120, null=True, blank=True)
    params = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ("report", "user")
        indexes = [
            models.Index(fields=["report", "user", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.user} -> {self.report} ({self.format})"
