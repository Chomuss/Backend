from __future__ import annotations

from celery import shared_task
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone

from ..models.domain import ReportRun

def _mail(to: str, subject: str, body: str) -> None:
    send_mail(
        subject,
        body,
        getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@sis-escolar.local"),
        [to],
        fail_silently=False,
    )

@shared_task(autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=5, rate_limit="30/m")
def notify_run_success_task(run_id: int) -> None:
    run = ReportRun.objects.select_related("report").get(pk=run_id)
    recipients = run.recipients_emails()
    if not recipients:
        return

    subject = f"Reporte listo — {run.report.name}"
    url = run.public_url or run.storage_path or "(adjunto)"

    body = (
        f"El reporte '{run.report.name}' finalizó OK el {timezone.now().astimezone().isoformat()}.\n"
        f"Descarga: {url}\n"
        f"Filas: {run.rows}"
    )

    for mail in recipients:
        _mail(mail, subject, body)


@shared_task(autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=5, rate_limit="30/m")
def notify_run_failure_task(run_id: int) -> None:
    run = ReportRun.objects.select_related("report").get(pk=run_id)
    recipients = run.recipients_emails()
    if not recipients:
        return

    subject = f"Reporte falló — {run.report.name}"
    body = (
        f"El reporte '{run.report.name}' falló.\n"
        f"Error: {run.error or '(sin detalle)'}"
    )

    for mail in recipients:
        _mail(mail, subject, body)


@shared_task(autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=3, rate_limit="6/m")
def daily_digest_task() -> int:
    return 0
