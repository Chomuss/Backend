from __future__ import annotations

from datetime import datetime

from django.db.models import Count
from django.db.models.functions import TruncDate

from ..models.domain import Document, DocumentTag

def stats_documents_by_status(*, date_from: datetime | None = None, date_to: datetime | None = None):
    qs = Document.objects.all()
    if date_from:
        qs = qs.filter(created_at__gte=date_from)
    if date_to:
        qs = qs.filter(created_at__lt=date_to)
    return list(qs.values("status").annotate(total=Count("id")).order_by("-total"))

def timeseries_documents(*, date_from: datetime | None = None, date_to: datetime | None = None, by: str = "day"):
    """
    Devuelve series temporales por día (default) de documentos creados.
    """
    qs = Document.objects.all()
    if date_from:
        qs = qs.filter(created_at__gte=date_from)
    if date_to:
        qs = qs.filter(created_at__lt=date_to)
    return list(
        qs.annotate(d=TruncDate("created_at"))
        .values("d")
        .annotate(total=Count("id"))
        .order_by("d")
    )

def duplicated_checksums(limit: int = 50):
    """
    Posibles duplicados de archivo por checksum.
    """
    return list(
        Document.objects.exclude(checksum="")
        .values("checksum")
        .annotate(n=Count("id"))
        .filter(n__gt=1)
        .order_by("-n")[:limit]
    )

def tag_cloud(limit: int = 50):
    return list(
        DocumentTag.objects.filter(active=True)
        .values("slug", "name")
        .annotate(usage=Count("documents"))
        .order_by("-usage", "name")[:limit]
    )
