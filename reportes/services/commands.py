from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional

from django.conf import settings
from django.utils import timezone

from ..models.domain import ReportDefinition, ReportRun
from ..models.choices import RunStatus, ExportFormat
from . import builders
from .exporters import CSVExporter, XLSXExporter
from .storage import LocalStorage
from ..tasks import process as task_process, alerts as task_alerts

def start_run(report_id: int, *, triggered_by_id: Optional[int] = None, params: dict | None = None) -> ReportRun:
    report = ReportDefinition.objects.get(pk=report_id)
    run = ReportRun.objects.create(report=report, triggered_by_id=triggered_by_id, params=params or {})
    return run

def mark_running(run: ReportRun) -> None:
    run.status = RunStatus.RUNNING
    run.started_at = timezone.now()
    run.error = ""
    run.save(update_fields=["status", "started_at", "error"])

def execute_report(run: ReportRun) -> int:
    data = builders.execute_definition(run.report, params=run.params)
    run.rows = len(data)
    tmp_dir = Path(getattr(settings, "MEDIA_ROOT", getattr(settings, "BASE_DIR", "."))) / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_csv = tmp_dir / f"run-{run.id}.csv"
    CSVExporter().export(data, tmp_csv)
    run.size_bytes = tmp_csv.stat().st_size
    run.checksum = hashlib.sha256(tmp_csv.read_bytes()).hexdigest()
    run.storage_path = str(tmp_csv)
    run.save(update_fields=["rows", "size_bytes", "checksum", "storage_path"])
    return run.rows

def finish_run_ok(run: ReportRun, *, rows_count: Optional[int] = None) -> None:
    run.status = RunStatus.SUCCESS
    run.finished_at = timezone.now()
    if rows_count is not None:
        run.rows = rows_count
    run.save(update_fields=["status", "finished_at", "rows"])

def finish_run_fail(run: ReportRun, *, error: str) -> None:
    run.status = RunStatus.FAILED
    run.finished_at = timezone.now()
    run.error = (error or "")[:8000]
    run.save(update_fields=["status", "finished_at", "error"])
    try:
        task_alerts.notify_run_failure_task.delay(run.id)
    except Exception:
        pass

def enqueue_run(report_id: int, *, triggered_by_id: Optional[int] = None, params: dict | None = None) -> ReportRun:
    run = start_run(report_id, triggered_by_id=triggered_by_id, params=params)
    task_process.run_report_task.delay(run.id)
    return run

def default_format_for_run(run_id: int) -> str:
    run = ReportRun.objects.select_related("report").get(pk=run_id)
    return run.report.default_format

def export_run(run_id: int, export_format: str = "csv") -> str:
    run = ReportRun.objects.get(pk=run_id)
    in_path = Path(run.storage_path)
    if not in_path.exists():
        execute_report(run)
        in_path = Path(run.storage_path)

    if export_format == ExportFormat.CSV:
        final_path = in_path
    elif export_format == ExportFormat.XLSX:
        data = _read_csv_as_dicts(in_path)
        out_xlsx = in_path.with_suffix(".xlsx")
        XLSXExporter().export(data, out_xlsx)
        final_path = out_xlsx
    else:
        raise NotImplementedError(f"Formato no soportado: {export_format}")

    return str(final_path)

def publish_file(run_id: int, path: str, backend: str = "local") -> str:
    run = ReportRun.objects.get(pk=run_id)
    rel_name = Path(path).name
    target_rel = f"{run.report.slug}/{rel_name}"
    storage = LocalStorage()
    abs_path, url = storage.save(target_rel, Path(path))
    run.storage_path = abs_path
    run.public_url = url or ""
    run.save(update_fields=["storage_path", "public_url"])
    return url or abs_path

def export_and_publish(run_id: int, export_format: str = "csv") -> str:
    out_path = export_run(run_id, export_format=export_format)
    return publish_file(run_id, out_path)

def notify_success(run_id: int, file_path: str | None = None) -> None:
    try:
        task_alerts.notify_run_success_task.delay(run_id)
    except Exception:
        pass

def enqueue_scheduled() -> int:
    count = 0
    for d in ReportDefinition.objects.active().with_schedule():
        enqueue_run(d.id)
        count += 1
    return count

def _read_csv_as_dicts(path: Path):
    import csv
    with path.open("r", encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        rows = list(r)
    if not rows:
        return []
    headers = rows[0]
    return [{headers[i]: row[i] if i < len(headers) else "" for i in range(len(headers))} for row in rows[1:]]
