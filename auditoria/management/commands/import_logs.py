from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from ...models.domain import AuditEvent, AuditChange


def _open_maybe_gzip(path: Path, encoding: str = "utf-8"):
    if str(path).endswith(".gz"):
        return io.TextIOWrapper(gzip.open(path, "rb"), encoding=encoding)
    return path.open("r", encoding=encoding)


def _parse_dt(s: Optional[str]) -> Optional[timezone.datetime]:
    if not s:
        return None
    dt = parse_datetime(s)
    if dt is None:
        return None
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _ct_from_value(v: Optional[str | int]) -> Optional[ContentType]:
    if v in (None, "", 0, "0"):
        return None
    if isinstance(v, int) or (isinstance(v, str) and v.isdigit()):
        try:
            return ContentType.objects.get(id=int(v))
        except ContentType.DoesNotExist:
            return None
    if isinstance(v, str) and "." in v:
        app, model = v.split(".", 1)
        try:
            return ContentType.objects.get(app_label=app, model=model.lower())
        except ContentType.DoesNotExist:
            return None
    return None


def _split_tags(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    s = str(v)
    # separadores comunes ; , |
    for sep in (";", ",", "|"):
        if sep in s:
            return [x.strip() for x in s.split(sep) if x.strip()]
    s = s.strip()
    return [s] if s else []


def _fingerprint(payload: Dict[str, Any]) -> str:
    """
    Huella estable para dedupe (no incluye timestamps).
    """
    pieces = [
        str(payload.get("app", "")),
        str(payload.get("verb", "")),
        str(payload.get("outcome", "")),
        str(payload.get("severity", "")),
        str(payload.get("actor_id") or ""),
        f'{payload.get("target_ct_id") or ""}:{payload.get("target_id") or ""}',
        f'{payload.get("related_ct_id") or ""}:{payload.get("related_id") or ""}',
        str(payload.get("request_id") or ""),
        str(payload.get("batch_id") or ""),
        str(payload.get("object_repr") or ""),
        ";".join(payload.get("tags") or []),
    ]
    return hashlib.sha1("|".join(pieces).encode("utf-8")).hexdigest()


class Command(BaseCommand):
    help = "Importa eventos de auditoría desde CSV o JSONL (admite .gz)."

    def add_arguments(self, parser):
        parser.add_argument("path", type=str, help="Ruta del archivo a importar (csv, jsonl, opcional .gz).")
        parser.add_argument(
            "--format",
            choices=["csv", "jsonl"],
            help="Formato del archivo (auto por extensión si se omite).",
        )
        parser.add_argument("--encoding", default="utf-8", help="Encoding de lectura (default utf-8).")
        parser.add_argument("--delimiter", default=",", help="Delimitador CSV (default ',').")
        parser.add_argument("--default-app", dest="default_app", default="", help="App por defecto si falta en filas.")
        parser.add_argument("--batch-size", type=int, default=500, help="Tamaño de lote (aplica a CSV).")
        parser.add_argument("--dedupe-window", type=int, default=0, help="Ventana de dedupe en segundos (0=sin dedupe).")
        parser.add_argument("--no-diffs", action="store_true", help="Ignora creación de AuditChange.")
        parser.add_argument("--dry-run", action="store_true", help="No escribe en DB, solo valida y cuenta.")

    def handle(self, *args, **opts):
        path = Path(opts["path"])
        if not path.exists():
            raise CommandError(f"Archivo no encontrado: {path}")

        fmt = opts.get("format")
        if not fmt:
            lower = path.name.lower()
            if lower.endswith(".jsonl") or lower.endswith(".jsonl.gz"):
                fmt = "jsonl"
            else:
                fmt = "csv"

        encoding = opts["encoding"]
        delimiter = opts["delimiter"]
        default_app = opts["default_app"] or ""
        batch_size = int(opts["batch_size"])
        dedupe_window = int(opts["dedupe_window"])
        no_diffs = bool(opts["no_diffs"])
        dry_run = bool(opts["dry_run"])

        created = 0
        skipped_dupe = 0
        invalid = 0
        processed = 0

        self.stdout.write(self.style.NOTICE(f"Importando {path} (formato={fmt})…"))

        if fmt == "csv":
            with _open_maybe_gzip(path, encoding=encoding) as fh:
                reader = csv.DictReader(fh, delimiter=delimiter)
                buffer: list[dict[str, Any]] = []
                for row in reader:
                    processed += 1
                    try:
                        payload, diffs = self._row_to_payload(row, default_app)
                    except Exception as e:
                        invalid += 1
                        if processed <= 5 or processed % 100 == 0:
                            self.stderr.write(self.style.WARNING(f"[{processed}] Fila inválida: {e}"))
                        continue

                    if self._is_duplicate(payload, dedupe_window):
                        skipped_dupe += 1
                        continue

                    if dry_run:
                        created += 1
                        continue

                    ev = self._create_event(payload)
                    if ev and not no_diffs and diffs:
                        self._create_changes(ev, diffs)
                    created += 1

                    # Progreso
                    if created % batch_size == 0:
                        self.stdout.write(f"  +{created} creados, {skipped_dupe} duplicados, {invalid} inválidos…")

        else:
            with _open_maybe_gzip(path, encoding=encoding) as fh:
                for line in fh:
                    processed += 1
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                        payload, diffs = self._obj_to_payload(obj, default_app)
                    except Exception as e:
                        invalid += 1
                        if processed <= 5 or processed % 100 == 0:
                            self.stderr.write(self.style.WARNING(f"[{processed}] JSONL inválido: {e}"))
                        continue

                    if self._is_duplicate(payload, dedupe_window):
                        skipped_dupe += 1
                        continue

                    if dry_run:
                        created += 1
                        continue

                    ev = self._create_event(payload)
                    if ev and not no_diffs and diffs:
                        self._create_changes(ev, diffs)
                    created += 1

                    if created % max(1, batch_size) == 0:
                        self.stdout.write(f"  +{created} creados, {skipped_dupe} duplicados, {invalid} inválidos…")

        self.stdout.write(self.style.SUCCESS(
            f"Listo. procesados={processed}, creados={created}, duplicados={skipped_dupe}, inválidos={invalid}"
        ))

    # ---------------- internal helpers ----------------
    def _row_to_payload(self, row: Dict[str, Any], default_app: str):
        obj = {k: (v if v != "" else None) for k, v in row.items()}
        return self._obj_to_payload(obj, default_app)

    def _obj_to_payload(self, obj: Dict[str, Any], default_app: str):
        occurred_at = _parse_dt(obj.get("occurred_at")) or timezone.now()
        app = obj.get("app") or default_app or "unknown"
        verb = obj.get("verb") or "UNKNOWN"
        outcome = obj.get("outcome") or "SUCCESS"
        severity = obj.get("severity") or "INFO"

        actor_id = self._to_int(obj.get("actor_id"))
        actor_username = obj.get("actor_username") or ""
        actor_email = obj.get("actor_email") or ""

        target_ct = _ct_from_value(obj.get("target_ct") or obj.get("target_ct_id"))
        related_ct = _ct_from_value(obj.get("related_ct") or obj.get("related_ct_id"))

        target_id = self._to_int(obj.get("target_id"))
        related_id = self._to_int(obj.get("related_id"))

        ip_address = obj.get("ip_address") or ""
        user_agent = obj.get("user_agent") or ""
        request_id = obj.get("request_id") or ""
        batch_id = obj.get("batch_id") or ""
        object_repr = obj.get("object_repr") or ""

        tags = _split_tags(obj.get("tags"))
        context = obj.get("context") or {}
        if isinstance(context, str):
            try:
                context = json.loads(context)
            except Exception:
                context = {"raw": context}

        diffs = obj.get("diffs") or []
        if isinstance(diffs, str):
            try:
                diffs = json.loads(diffs)
            except Exception:
                diffs = []

        payload = {
            "occurred_at": occurred_at,
            "app": app,
            "verb": verb,
            "outcome": outcome,
            "severity": severity,
            "actor_id": actor_id,
            "actor_username": actor_username,
            "actor_email": actor_email,
            "target_ct_id": target_ct.id if target_ct else None,
            "target_id": target_id,
            "related_ct_id": related_ct.id if related_ct else None,
            "related_id": related_id,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "request_id": request_id,
            "batch_id": batch_id,
            "object_repr": object_repr,
            "tags": tags,
            "context": context,
        }
        payload["fingerprint"] = _fingerprint(payload)
        return payload, diffs

    def _is_duplicate(self, payload: Dict[str, Any], dedupe_window: int) -> bool:
        if dedupe_window <= 0:
            return False
        when = payload["occurred_at"]
        start = when - timezone.timedelta(seconds=dedupe_window)
        end = when + timezone.timedelta(seconds=dedupe_window)
        return AuditEvent.objects.filter(
            occurred_at__gte=start,
            occurred_at__lte=end,
            app=payload["app"],
            verb=payload["verb"],
            outcome=payload["outcome"],
            actor_id=payload["actor_id"],
            target_ct_id=payload["target_ct_id"],
            target_id=payload["target_id"],
            request_id=payload["request_id"],
            fingerprint=payload["fingerprint"],
        ).exists()

    @transaction.atomic
    def _create_event(self, payload: Dict[str, Any]) -> Optional[AuditEvent]:
        ev = AuditEvent.objects.create(**payload)
        return ev

    def _create_changes(self, ev: AuditEvent, diffs: Iterable[dict[str, Any]]):
        rows = []
        for d in diffs:
            rows.append(
                AuditChange(
                    event=ev,
                    field=str(d.get("field", ""))[:120],
                    old_value=d.get("old"),
                    new_value=d.get("new"),
                    value_type=str(d.get("type", "RAW"))[:16],
                )
            )
        if rows:
            AuditChange.objects.bulk_create(rows, batch_size=500)

    @staticmethod
    def _to_int(v: Any) -> Optional[int]:
        if v in (None, "", "null", "None"):
            return None
        try:
            return int(v)
        except Exception:
            return None
