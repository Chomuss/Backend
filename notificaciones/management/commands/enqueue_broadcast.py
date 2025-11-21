from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import List, Optional

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from ...services import commands as cmd


def _read_recipients(
    recipients: Optional[str],
    recipients_file: Optional[str],
) -> List[str]:
    out: List[str] = []
    if recipients:
        out.extend([x.strip() for x in recipients.split(",") if x.strip()])
    if recipients_file:
        p = Path(recipients_file)
        if not p.exists():
            raise CommandError(f"Archivo de destinatarios no existe: {recipients_file}")
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                out.append(s)
    if not out:
        raise CommandError("Debe indicar destinatarios con --recipients o --recipients-file.")
    seen = set()
    deduped = []
    for r in out:
        if r not in seen:
            seen.add(r)
            deduped.append(r)
    return deduped


def _parse_json(value: Optional[str]) -> dict:
    """
    Permite pasar JSON literal o @ruta/a/archivo.json
    """
    if not value:
        return {}
    v = value.strip()
    if v.startswith("@"):
        p = Path(v[1:])
        if not p.exists():
            raise CommandError(f"Archivo de contexto no existe: {p}")
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            raise CommandError(f"JSON inválido en archivo {p}: {e}")
    try:
        return json.loads(v)
    except Exception as e:
        raise CommandError(f"JSON inválido: {e}")


def _parse_schedule(schedule: Optional[str], delay_minutes: Optional[int]) -> Optional[timezone.datetime]:
    if schedule:
        dt = parse_datetime(schedule)
        if not dt:
            raise CommandError("Formato de --schedule inválido. Use ISO-8601, ej: 2025-10-12T10:00:00Z")
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone.get_current_timezone())
        return dt
    if delay_minutes:
        return timezone.now() + timezone.timedelta(minutes=int(delay_minutes))
    return None


class Command(BaseCommand):
    help = "Encola una difusión/broadcast de notificaciones para múltiples destinatarios."

    def add_arguments(self, parser):
        parser.add_argument("--channel", default="EMAIL", help="EMAIL|SMS|PUSH|WEBHOOK (por defecto: EMAIL)")
        parser.add_argument("--topic", default="", help="Slug del topic (opcional).")
        parser.add_argument("--template", dest="template_code", default="", help="Código de plantilla (opcional).")
        parser.add_argument("--locale", default="es-CL", help="Locale para la plantilla (por defecto: es-CL).")

        parser.add_argument("--subject", default="", help="Asunto (EMAIL/PUSH). Ignorado si usas plantilla que ya lo define.")
        parser.add_argument("--body", default="", help="Cuerpo del mensaje (si no usas plantilla).")

        parser.add_argument("--context", default="", help="JSON o @archivo.json para variables de plantilla.")
        parser.add_argument("--metadata", default="", help="JSON o @archivo.json de metadatos (opcional).")

        parser.add_argument("--priority", default="NORMAL", help="LOW|NORMAL|HIGH|CRITICAL (por defecto: NORMAL)")
        parser.add_argument("--schedule", default="", help="Fecha/hora ISO-8601 (UTC o con TZ) para programar.")
        parser.add_argument("--delay-minutes", type=int, default=0, help="Programar en N minutos (si no usas --schedule).")

        parser.add_argument("--recipients", default="", help="Lista separada por comas.")
        parser.add_argument("--recipients-file", default="", help="Archivo con un destinatario por línea.")
        parser.add_argument("--dry-run", action="store_true", help="No crea nada; muestra lo que haría.")
        parser.add_argument("--limit", type=int, default=0, help="Máximo de destinatarios a encolar (0 = todos).")

    def handle(self, *args, **opts):
        channel = opts["channel"].strip().upper()
        topic = (opts["topic"] or "").strip() or None
        template_code = (opts["template_code"] or "").strip() or None
        locale = (opts["locale"] or "es-CL").strip()

        subject = (opts["subject"] or "").strip()
        body = (opts["body"] or "").strip()

        context = _parse_json(opts.get("context"))
        metadata = _parse_json(opts.get("metadata"))
        priority = (opts["priority"] or "NORMAL").strip().upper()
        scheduled_at = _parse_schedule(opts.get("schedule"), opts.get("delay_minutes"))

        recipients = _read_recipients(opts.get("recipients"), opts.get("recipients_file"))
        if opts["limit"] and len(recipients) > opts["limit"]:
            recipients = recipients[: int(opts["limit"])]

        if not template_code and not body:
            raise CommandError("Debe indicar --template o --body.")

        dry = bool(opts.get("dry_run"))

        self.stdout.write(self.style.NOTICE(f"Broadcast → channel={channel} recipients={len(recipients)}"))
        if dry:
            self.stdout.write(self.style.WARNING("DRY-RUN: No se crearán notificaciones."))

        created = 0
        for rcpt in recipients:
            payload = dict(
                channel=channel,
                recipient=rcpt,
                priority=priority,
                topic_slug=topic,
                template_code=template_code,
                locale=locale,
                subject=subject or None,
                body=body or None,
                context=context or {},
                metadata=metadata or {},
                scheduled_at=scheduled_at,
            )
            if dry:
                created += 1
                continue
            res = cmd.enqueue_notification(**payload)
            if not res.ok:
                self.stderr.write(self.style.ERROR(f"Fallo encolar {rcpt}: {res.detail}"))
                continue
            created += 1

        self.stdout.write(self.style.SUCCESS(f"Listo. Encoladas: {created}"))
        return 0
