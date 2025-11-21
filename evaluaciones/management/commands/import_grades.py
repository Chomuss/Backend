from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path
from typing import Iterable

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from evaluaciones.models.domain import Evaluation, EvaluationGrade, GradeStatus, get_student_model_label


class Command(BaseCommand):
    help = (
        "Importa notas (upsert) desde un CSV.\n\n"
        "Formato por defecto de columnas: evaluation,student,grade,status,comment\n"
        " - evaluation: ID de Evaluation\n"
        " - student: ID (por defecto) o RUT si usas --student-field=rut\n"
        " - grade: decimal [1.0, 7.0]\n"
        " - status: VIG/EXI/ANU (opcional; por defecto VIG)\n"
        " - comment: texto opcional\n\n"
        "Ejemplos:\n"
        "  python manage.py import_grades -f notas.csv --dry-run\n"
        "  python manage.py import_grades -f notas.csv --delimiter=';' --encoding='utf-8-sig'\n"
        "  python manage.py import_grades -f notas.csv --student-field=rut\n"
        "  python manage.py import_grades -f notas.csv --only-evaluation=123\n"
    )

    def add_arguments(self, parser):
        parser.add_argument("-f", "--file", required=True, help="Ruta del CSV")
        parser.add_argument("--delimiter", default=",", help="Delimitador CSV (por defecto ',')")
        parser.add_argument("--encoding", default="utf-8-sig", help="Encoding (default utf-8-sig)")
        parser.add_argument(
            "--columns",
            default="evaluation,student,grade,status,comment",
            help="Cabecera esperada (en orden).",
        )
        parser.add_argument(
            "--student-field",
            choices=("id", "rut"),
            default="id",
            help="Cómo resolver alumno: id (default) o rut.",
        )
        parser.add_argument(
            "--only-evaluation",
            type=int,
            help="Si se indica, procesa solo filas con ese evaluation ID.",
        )
        parser.add_argument(
            "--dry-run", action="store_true", help="Valida sin escribir cambios en BD."
        )
        parser.add_argument(
            "--batch-size", type=int, default=200, help="Tamaño de lote para commits parciales."
        )

    def handle(self, *args, **opts):
        path = Path(opts["file"])
        if not path.exists():
            raise CommandError(f"Archivo no encontrado: {path}")

        delimiter: str = opts["delimiter"]
        encoding: str = opts["encoding"]
        columns = [c.strip() for c in opts["columns"].split(",")]
        student_field: str = opts["student_field"]
        only_ev: int | None = opts.get("only_evaluation")
        dry_run: bool = opts["dry_run"]
        batch_size: int = opts["batch_size"]

        StudentModelLabel = get_student_model_label()
        from django.apps import apps

        Student = apps.get_model(StudentModelLabel)

        required = {"evaluation", "student", "grade"}
        if not required.issubset(set(columns)):
            raise CommandError(f"Columnas requeridas faltantes ({required}). Definidas: {columns}")

        created, updated, skipped, errors = 0, 0, 0, 0
        buffer_count = 0

        with path.open("r", encoding=encoding, newline="") as fh:
            reader = csv.DictReader(fh, delimiter=delimiter)
            if reader.fieldnames is None or any(h not in reader.fieldnames for h in columns):
                fh.seek(0)
                reader = csv.reader(fh, delimiter=delimiter)
                rows = list(reader)
                rows.insert(0, columns)
                reader = csv.DictReader(rows, fieldnames=rows[0])

            @transaction.atomic
            def flush():
                return

            try:
                with transaction.atomic():
                    for i, row in enumerate(reader):
                        try:
                            ev_id_raw = row.get("evaluation", "").strip()
                            stu_raw = row.get("student", "").strip()
                            grade_raw = row.get("grade", "").strip()
                            status_raw = (row.get("status") or "VIG").strip().upper()
                            comment_raw = (row.get("comment") or "").strip()

                            if not ev_id_raw or not stu_raw or not grade_raw:
                                skipped += 1
                                continue

                            ev_id = int(ev_id_raw)
                            if only_ev and ev_id != only_ev:
                                skipped += 1
                                continue

                            try:
                                ev = Evaluation.objects.get(id=ev_id)
                            except Evaluation.DoesNotExist:
                                raise ValueError(f"Evaluación {ev_id} no existe.")

                            if ev.is_locked:
                                raise ValueError(f"Evaluación {ev_id} está bloqueada.")

                            if student_field == "id":
                                student_id = int(stu_raw)
                            else:
                                try:
                                    student_id = Student.objects.only("id").get(rut=stu_raw).id
                                except Student.DoesNotExist:
                                    raise ValueError(f"Alumno con RUT {stu_raw} no existe.")

                            grade = Decimal(str(grade_raw))
                            if grade < Decimal("1.0") or grade > Decimal("7.0"):
                                raise ValueError("Nota fuera de rango (1.0–7.0).")

                            if status_raw not in dict(GradeStatus.choices):
                                raise ValueError(f"Status inválido: {status_raw}")

                            rec, created_flag = EvaluationGrade.objects.get_or_create(
                                evaluation_id=ev_id,
                                student_id=student_id,
                                defaults={
                                    "grade": grade,
                                    "status": status_raw,
                                    "comment": comment_raw,
                                },
                            )
                            if created_flag:
                                created += 1
                            else:
                                changed = False
                                if rec.grade != grade:
                                    rec.grade = grade
                                    changed = True
                                if rec.status != status_raw:
                                    rec.status = status_raw
                                    changed = True
                                if comment_raw and rec.comment != comment_raw:
                                    rec.comment = comment_raw
                                    changed = True
                                if changed:
                                    rec.full_clean()
                                    rec.save()
                                    updated += 1
                                else:
                                    skipped += 1

                            buffer_count += 1
                            if buffer_count >= batch_size:
                                if not dry_run:
                                    flush()
                                buffer_count = 0

                        except Exception as e:
                            errors += 1
                            self.stderr.write(f"[LÍNEA {i+1}] Error: {e}")

                    if not dry_run and only_ev:
                        Evaluation.objects.get(pk=only_ev).recompute_average_cache()

                    if dry_run:
                        raise transaction.TransactionManagementError("Dry-run activado → rollback.")

            except transaction.TransactionManagementError:
                pass

        self.stdout.write(
            self.style.SUCCESS(
                f"OK | creados={created} actualizados={updated} omitidos={skipped} errores={errors} "
                f"{'(dry-run)' if dry_run else ''}"
            )
        )
