from __future__ import annotations

from django.core.management.base import BaseCommand

from ...tasks.process import process_outbox_batch, requeue_stuck


class Command(BaseCommand):
    help = "Reencola notificaciones atascadas (PROCESSING) y opcionalmente procesa una tanda."

    def add_arguments(self, parser):
        parser.add_argument("--older-than-minutes", type=int, default=10, help="Considerar atascadas si > N minutos (def: 10).")
        parser.add_argument("--process", action="store_true", help="Tras reencolar, procesar una tanda.")
        parser.add_argument("--limit", type=int, default=50, help="Cantidad a procesar si --process (def: 50).")
        parser.add_argument("--channel", default="", help="Filtrar canal al procesar (opcional).")

    def handle(self, *args, **opts):
        older = int(opts["older_than_minutes"])
        count = requeue_stuck(older_than_minutes=older)
        self.stdout.write(self.style.NOTICE(f"Reencoladas (PROCESSING → RETRY): {count}"))

        if opts["process"]:
            ch = (opts["channel"] or "").strip().upper() or None
            limit = int(opts["limit"])
            res = process_outbox_batch(limit=limit, channel=ch)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Procesadas={res['processed']} | Enviadas={res['sent']} | Fallidas={res['failed']}"
                )
            )
