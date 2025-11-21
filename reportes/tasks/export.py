from __future__ import annotations
from celery import shared_task
from ..services import commands as cmd

@shared_task(autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=3, rate_limit="10/m", acks_late=True)
def export_run_to_csv_task(run_id: int) -> str:
    return cmd.export_run(run_id, export_format="csv")

@shared_task(autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=3, rate_limit="10/m", acks_late=True)
def export_run_to_xlsx_task(run_id: int) -> str:
    return cmd.export_run(run_id, export_format="xlsx")
