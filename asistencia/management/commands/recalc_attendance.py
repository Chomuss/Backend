from __future__ import annotations

from django.core.management.base import BaseCommand
from asistencia.tasks.process import recompute_summaries_task


class Command(BaseCommand):
    help = "Recalcula los resúmenes de asistencia (AttendanceSummary)."

    def add_arguments(self, parser):
        parser.add_argument("--period", type=int, help="ID de período (opcional)")
        parser.add_argument("--course-subject", type=int, help="ID de CourseSubject (opcional)")
        parser.add_argument("--student", type=int, help="ID de estudiante (opcional)")
        parser.add_argument(
            "--async",
            dest="as_async",
            action="store_true",
            help="Encolar en Celery en lugar de ejecutar inline.",
        )

    def handle(self, *args, **opts):
        kwargs = {
            "period_id": opts.get("period"),
            "course_subject_id": opts.get("course_subject"),
            "student_id": opts.get("student"),
        }
        if opts.get("as_async"):
            recompute_summaries_task.delay(**kwargs)
            self.stdout.write(self.style.SUCCESS("Tarea encolada en Celery."))
        else:
            res = recompute_summaries_task.apply(args=(), kwargs=kwargs).get()
            self.stdout.write(self.style.SUCCESS(f"Recalculo OK → {res}"))
