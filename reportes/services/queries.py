from django.db.models import Avg, Max
from ..models.domain import ReportRun

def runs_summary(report_id: int) -> dict:
    qs = ReportRun.objects.filter(report_id=report_id)
    return {
        "total": qs.count(),
        "success": qs.filter(status="SUCCESS").count(),
        "failed": qs.filter(status="FAILED").count(),
        "last": qs.aggregate(last=Max("finished_at"))["last"],
        "avg_rows": qs.aggregate(a=Avg("rows"))["a"],
    }
