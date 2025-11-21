from __future__ import annotations

import json
from datetime import datetime
from typing import Optional

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from mensajeria.models.domain import BroadcastCampaign, MessageTemplate, Contact, OutboxMessage

from mensajeria.tasks.process import worker_run_once

def _parse_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        # ISO / "YYYY-MM-DD HH:MM"
        try:
            return datetime.fromisoformat(val)
        except Exception:
            return datetime.strptime(val, "%Y-%m-%d %H:%M")
    except Exception:
        raise CommandError("Fecha inválida para --schedule-at (use ISO o 'YYYY-MM-DD HH:MM')")


class Command(BaseCommand):
    help = (
        "Crea/ejecuta una campaña de difusión. "
        "Opciones: --campaign-id EXISTENTE o --template CODE "
        "[--channel EMAIL|SMS] [--filter-tag t1,t2] [--filter-json '{...}'] "
        "[--schedule-now | --schedule-at 'YYYY-MM-DD HH:MM'] [--limit N] [--dry-run] [--deliver]"
    )

    def add_arguments(self, parser):
        parser.add_argument("--campaign-id", type=int, help="ID de campaña existente")
        parser.add_argument("--template", type=str, help="Código de plantilla activa")
        parser.add_argument("--channel", type=str, default="", help="Forzar canal si la plantilla admite varios")
        parser.add_argument("--filter-tag", type=str, default="", help="Filtrar contactos por tags (coma)")
        parser.add_argument("--filter-json", type=str, default="", help="Filtro JSON adicional {'active': true}")
        parser.add_argument("--schedule-now", action="store_true", help="Programa ahora mismo")
        parser.add_argument("--schedule-at", type=str, default="", help="Programa en fecha/hora específica")
        parser.add_argument("--limit", type=int, default=0, help="Máximo de destinatarios (0=sin límite)")
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--deliver", action="store_true", help="Tras encolar, intenta entregar (worker una pasada)")
        parser.add_argument("--batch-size", type=int, default=200, help="Tamaño del batch para el worker")

    @transaction.atomic
    def handle(self, *args, **opts):
        campaign_id = opts.get("campaign_id")
        tpl_code = opts.get("template")
        force_channel = (opts.get("channel") or "").strip() or None
        filter_tag = (opts.get("filter_tag") or "").strip()
        filter_json = (opts.get("filter_json") or "").strip()
        schedule_now = bool(opts.get("schedule_now"))
        schedule_at = _parse_dt(opts.get("schedule_at") or None)
        limit = int(opts.get("limit") or 0)
        dry_run = bool(opts.get("dry_run"))
        deliver = bool(opts.get("deliver"))
        batch_size = int(opts.get("batch_size") or 200)

        # 1) Obtener o crear campaña
        campaign: BroadcastCampaign
        if campaign_id:
            campaign = BroadcastCampaign.objects.filter(pk=campaign_id).first()
            if not campaign:
                raise CommandError(f"Campaña no encontrada: {campaign_id}")
        else:
            if not tpl_code:
                raise CommandError("Si no especificas --campaign-id debes indicar --template CODE")
            tpl = MessageTemplate.objects.filter(code__iexact=tpl_code).first()
            if not tpl:
                raise CommandError(f"Plantilla no encontrada: {tpl_code}")
            channel = force_channel or getattr(tpl, "channel", "EMAIL")
            campaign = BroadcastCampaign.objects.create(
                name=f"Broadcast {tpl.code} {timezone.now():%Y-%m-%d %H:%M}",
                template=tpl,
                channel=channel,
                status="DRAFT",
            )

        # 2) Destinatarios
        cqs = Contact.objects.all()
        if filter_tag and hasattr(Contact, "tags"):
            tags = [t.strip() for t in filter_tag.split(",") if t.strip()]
            cqs = cqs.filter(tags__overlap=tags)
        if filter_json:
            try:
                extra = json.loads(filter_json)
                if isinstance(extra, dict):
                    cqs = cqs.filter(**extra)
            except Exception:
                raise CommandError("--filter-json debe ser un JSON dict válido")
        cqs = cqs.order_by("id")
        if limit:
            cqs = cqs[:limit]

        total = cqs.count()
        scheduled_at = timezone.now() if schedule_now else timezone.make_aware(schedule_at) if schedule_at else None

        # 3) Encolar Outbox
        enqueued = 0
        subject_tpl = getattr(campaign.template, "subject", "") if campaign.template_id else ""
        body_tpl = getattr(campaign.template, "body", "") if campaign.template_id else ""
        channel = getattr(campaign, "channel", "EMAIL")

        for c in cqs:
            # Seleccionar destino según canal
            to_email = getattr(c, "email", None) if channel == "EMAIL" else None
            to_phone = getattr(c, "phone", None) if channel in {"SMS", "WHATSAPP"} else None
            if not to_email and not to_phone:
                continue

            ob = OutboxMessage(
                campaign=campaign,
                channel=channel,
                subject=subject_tpl.format(name=getattr(c, "name", "") or f"ID {c.id}"),
                body=body_tpl.format(name=getattr(c, "name", "") or f"ID {c.id}"),
                to_email=to_email,
                to_phone=to_phone,
                status="SCHEDULED" if scheduled_at else "PENDING",
            )
            if scheduled_at and hasattr(ob, "scheduled_at"):
                ob.scheduled_at = scheduled_at
            if not dry_run:
                ob.save()
            enqueued += 1

        # 4) Actualizar campaña
        if not dry_run:
            campaign.total_recipients = enqueued if hasattr(campaign, "total_recipients") else getattr(campaign, "total_recipients", None)
            campaign.status = "QUEUED"
            campaign.save(update_fields=[f for f in ["total_recipients", "status"] if hasattr(campaign, f)])

        self.stdout.write(self.style.SUCCESS(f"Campaña #{campaign.id} → encolados={enqueued}/{total} dry_run={dry_run}"))

        # 5) Entregar
        if deliver and not dry_run:
            done = worker_run_once(batch_size=batch_size)
            self.stdout.write(self.style.HTTP_INFO(f"Entregas procesadas (batch): {done}"))
