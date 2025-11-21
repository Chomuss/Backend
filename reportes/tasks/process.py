from __future__ import annotations

from celery import shared_task
from django.db import transaction

from ..models.domain import ReportRun
from ..services import commands as cmd

@shared_task(autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=3, rate_limit="20/m", acks_late=True)
def run_report_task(run_id: int) -> int:
    run = ReportRun.objects.select_related("report").get(pk=run_id)
    try:
        with transaction.atomic():
            cmd.mark_running(run)
        rows = cmd.execute_report(run)
        cmd.finish_run_ok(run, rows_count=rows)
        fmt = cmd.default_format_for_run(run_id)
        path = cmd.export_and_publish(run_id, export_format=fmt)
        cmd.notify_success(run_id, file_path=path)
        return rows
    except Exception as exc:
        cmd.finish_run_fail(run, error=str(exc))
        raise

@shared_task(autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=3, rate_limit="10/m")
def schedule_due_reports_task() -> int:
    return cmd.enqueue_scheduled()
