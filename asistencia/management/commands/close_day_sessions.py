from __future__ import annotations

from django.core.management.base import BaseCommand
from asistencia.tasks.process import close_expired_sessions_task


class Command(BaseCommand):
    help = "Cierra todas las sesiones abiertas con fecha <= dada (por defecto, hoy)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--date",
            help="Fecha límite (YYYY-MM-DD). Si se omite, usa la fecha local de hoy.",
        )
        parser.add_argument(
            "--async",
            dest="as_async",
            action="store_true",
            help="Encolar en Celery en lugar de ejecutar inline.",
        )

    def handle(self, *args, **opts):
        if opts.get("as_async"):
            close_expired_sessions_task.delay(on_or_before=opts.get("date"))
            self.stdout.write(self.style.SUCCESS("Tarea encolada en Celery."))
        else:
            res = close_expired_sessions_task.apply(
                args=(), kwargs={"on_or_before": opts.get("date")}
            ).get()
            self.stdout.write(self.style.SUCCESS(f"Cierre OK → {res}"))
