from django.db import models

class ReportDefinitionQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def with_schedule(self):
        return self.filter(is_active=True).exclude(schedule_cron__isnull=True).exclude(schedule_cron="")

class ReportRunQuerySet(models.QuerySet):
    def successful(self):
        return self.filter(status="SUCCESS")

    def failed(self):
        return self.filter(status="FAILED")

    def running(self):
        return self.filter(status="RUNNING")

    def for_report(self, report_id: int):
        return self.filter(report_id=report_id)
