from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Optional

from django.core.files.base import ContentFile
from django.utils.timezone import localtime

from ..models.domain import Document, StorageAsset


def export_documents_csv(
    *, from_dt: Optional[datetime] = None, to_dt: Optional[datetime] = None, folder_id: Optional[int] = None
) -> ContentFile:
    """
    Genera CSV con metadatos de documentos.
    """
    headers = [
        "id", "title", "template_id", "status",
        "file_mime", "file_size", "checksum",
        "folder_id", "author_id",
        "created_at", "updated_at",
    ]
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)

    qs = Document.objects.all()
    if from_dt:
        qs = qs.filter(created_at__gte=from_dt)
    if to_dt:
        qs = qs.filter(created_at__lte=to_dt)
    if folder_id:
        qs = qs.filter(folder_id=folder_id)

    for d in qs.iterator():
        writer.writerow([
            d.id, d.title, d.template_id, d.status,
            d.file_mime or "", d.file_size or 0, d.checksum or "",
            d.folder_id or "", d.author_id or "",
            localtime(d.created_at).isoformat() if d.created_at else "",
            localtime(d.updated_at).isoformat() if d.updated_at else "",
        ])

    data = output.getvalue()
    return ContentFile(("\ufeff" + data).encode("utf-8"), name="documentos.csv")


def export_and_store_asset(
    *, tag: str = "export", from_dt: Optional[datetime] = None, to_dt: Optional[datetime] = None, folder_id: Optional[int] = None
) -> StorageAsset:
    """
    Exporta CSV y lo guarda como StorageAsset para auditoría/descarga posterior.
    """
    cf = export_documents_csv(from_dt=from_dt, to_dt=to_dt, folder_id=folder_id)
    asset = StorageAsset.objects.create(
        code=f"export-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
        name="documentos.csv",
        tag=tag,
    )
    asset.file.save("documentos.csv", cf, save=True)
    return asset
