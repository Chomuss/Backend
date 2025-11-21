from __future__ import annotations



from django.core.management.base import BaseCommand
from django.utils import timezone

from evaluaciones.models.domain import Evaluation
from evaluaciones.tasks.process import recompute_eval_avg as task_recompute


class Command(BaseCommand):
    help = (
        "Recalcula el avg_cache de evaluaciones.\n"
        "Usa Celery por defecto. Con --sync lo hace en el proceso actual.\n\n"
        "Ejemplos:\n"
        "  python manage.py recalc_grades --since-days=7\n"
        "  python manage.py recalc_grades --evaluation 12 15 20 --sync\n"
    )

    def add_arguments(self, parser):
        parser.add_argument("--evaluation", nargs="*", type=int, help="IDs de Evaluations")
        parser.add_argument("--since-days", type=int, default=3, help="Filtro por actualización reciente")
        parser.add_argument("--sync", action="store_true", help="Ejecutar sin Celery")

    def handle(self, *args, **opts):
        eval_ids = opts.get("evaluation")
        since_days = int(opts["since_days"])
        use_sync = bool(opts["sync"])

        if eval_ids:
            ids = eval_ids
        else:
            since = timezone.now() - timezone.timedelta(days=since_days)
            ids = list(Evaluation.objects.filter(updated_at__gte=since).values_list("id", flat=True))

        if not ids:
            self.stdout.write(self.style.WARNING("No hay evaluaciones para recalcular."))
            return

        if use_sync:
            result = task_recompute.run(evaluation_ids=ids)
            self.stdout.write(self.style.SUCCESS(f"SYNC OK: {result}"))
        else:
            async_result = task_recompute.delay(evaluation_ids=ids)
            self.stdout.write(self.style.SUCCESS(f"Tarea encolada: {async_result.id}"))
