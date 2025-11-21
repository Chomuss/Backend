from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from ...models.domain import Document, DocumentVersion, StorageAsset


class Command(BaseCommand):
    help = "Purga documentos/versions/assets antiguos o con estados específicos. Soporta soft-delete y hard-delete."

    def add_arguments(self, parser):
        parser.add_argument("--status", choices=["FAILED", "PENDING", "RENDERED", "ANY"], default="FAILED",
                            help="Filtrar por estado de documento (ANY = cualquiera).")
        parser.add_argument("--older-than-days", type=int, default=30, help="Antigüedad mínima en días.")
        parser.add_argument("--versions-keep", type=int, default=None, help="Mantener N últimas versiones por documento.")
        parser.add_argument("--orphans", action="store_true", help="Eliminar versiones huérfanas y assets sin archivo.")
        parser.add_argument("--hard", action="store_true", help="Hard delete (borra filas y archivos).")
        parser.add_argument("--dry-run", action="store_true", help="Solo muestra conteos.")

    def handle(self, *args, **opts):
        status = opts["status"]
        days = int(opts["older_than_days"])
        keep = opts.get("versions_keep")
        orphans = bool(opts.get("orphans"))
        hard = bool(opts.get("hard"))
        dry = bool(opts.get("dry_run"))

        cutoff = timezone.now() - timedelta(days=days)
        self.stdout.write(f"Criterio: status={status} older_than={days}d hard={hard} dry={dry}")

        # ---------------------------
        # Documents
        # ---------------------------
        dqs = Document.objects.filter(updated_at__lte=cutoff)
        if status != "ANY":
            dqs = dqs.filter(status=status)
        dcount = dqs.count()
        self.stdout.write(f"- documentos candidatos: {dcount}")

        if not dry:
            if hard:
                for d in dqs.iterator():
                    d.delete()
                    d.hard_delete()
            else:
                dqs.update(is_deleted=True, deleted_at=timezone.now())

        # ---------------------------
        # Versions: mantener últimas
        # ---------------------------
        vremoved = 0
        if keep is not None:
            for doc_id in Document.objects.values_list("id", flat=True):
                ids = list(
                    DocumentVersion.objects.filter(document_id=doc_id)
                    .order_by("-number", "-created_at", "-id")
                    .values_list("id", flat=True)
                )
                if len(ids) > keep:
                    to_delete = ids[keep:]
                    vremoved += len(to_delete)
                    if not dry:
                        if hard:
                            DocumentVersion.objects.filter(id__in=to_delete).delete()
                        else:
                            DocumentVersion.objects.filter(id__in=to_delete).delete()
            self.stdout.write(f"- versiones purgadas (manteniendo {keep}): {vremoved}")

        # ---------------------------
        # Huérfanos / assets sin archivo
        # ---------------------------
        a_deleted = 0
        v_orphan = 0
        if orphans:
            vqs = DocumentVersion.objects.exclude(document_id__in=Document.objects.values_list("id", flat=True))
            v_orphan = vqs.count()
            if not dry:
                vqs.delete()

            aqs = StorageAsset.objects.filter(file="")
            a_deleted = aqs.count()
            if not dry:
                aqs.delete()
            self.stdout.write(f"- versiones huérfanas: {v_orphan} • assets sin archivo: {a_deleted}")

        self.stdout.write(self.style.SUCCESS("OK • purge finalizado"))
