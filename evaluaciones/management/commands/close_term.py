from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from evaluaciones.models.domain import PeriodClosure, Evaluation


class Command(BaseCommand):
    help = (
        "Cierra o reabre el periodo (CourseSubject/Period) de Evaluaciones.\n\n"
        "Ejemplos:\n"
        "  python manage.py close_term --course-subject=123 --period=2025 --notes='Cierre fin de semestre'\n"
        "  python manage.py close_term --course-subject=123 --period=2025 --reopen\n"
    )

    def add_arguments(self, parser):
        parser.add_argument("--course-subject", type=int, required=True, help="ID de CourseSubject")
        parser.add_argument("--period", type=int, required=True, help="ID de AcademicPeriod")
        parser.add_argument("--notes", default="", help="Notas para el registro de cierre")
        parser.add_argument("--reopen", action="store_true", help="Reabrir en vez de cerrar")

    def handle(self, *args, **opts):
        cs = int(opts["course_subject"])
        period = int(opts["period"])
        notes = opts.get("notes", "")
        reopen = bool(opts["reopen"])

        closure, _ = PeriodClosure.objects.get_or_create(course_subject_id=cs, period_id=period)

        if reopen:
            if not closure.is_closed:
                self.stdout.write(self.style.WARNING("El cierre ya estaba abierto."))
                return
            closure.reopen(by_user=None, notes=notes or "Reapertura por CLI.")
            self.stdout.write(self.style.SUCCESS(f"Reabierto cierre CS={cs} / Period={period}."))
            return

        if closure.is_closed:
            self.stdout.write(self.style.WARNING("El periodo ya estaba cerrado."))
            return

        closure.close(by_user=None, notes=notes or "Cierre por CLI.")
        self.stdout.write(
            self.style.SUCCESS(
                f"Cierre ejecutado. Suma ponderaciones={closure.weights_sum_snapshot} | exact_100={closure.weights_exact_100}"
            )
        )
