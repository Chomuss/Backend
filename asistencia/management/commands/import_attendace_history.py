from __future__ import annotations

import csv

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

try:
    from asistencia.models.domain import AttendanceRecord, AttendanceSession, AttendanceStatus
except Exception:
    from ...models import AttendanceRecord, AttendanceSession, AttendanceStatus


class Command(BaseCommand):
    help = "Importa historial de asistencia desde CSV."

    def add_arguments(self, parser):
        parser.add_argument("--file", required=True, help="Ruta del CSV")
        parser.add_argument(
            "--session-id",
            type=int,
            help="ID de sesión destino (si no se provee, se intentará crear/usar una por fila).",
        )
        parser.add_argument(
            "--date-field",
            default="date",
            help="Nombre de columna fecha (cuando no se provee session-id). Default: date",
        )
        parser.add_argument(
            "--cs-field",
            default="course_subject_id",
            help="Nombre de columna course_subject_id. Default: course_subject_id",
        )
        parser.add_argument(
            "--status-field",
            default="status",
            help="Nombre de columna status (P/A/T/J/E/S). Default: status",
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        path = opts["file"]
        session_id = opts.get("session_id")
        date_field = opts["date_field"]
        cs_field = opts["cs_field"]
        status_field = opts["status_field"]

        created = 0
        updated = 0
        with open(path, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for i, row in enumerate(reader, start=1):
                try:
                    student_id = int(row["student_id"])
                except Exception as e:
                    raise CommandError(f"Fila {i}: student_id inválido ({e})")

                minutes_late = int(row.get("minutes_late") or 0)
                status_val = (row.get(status_field) or "P").strip().upper()
                if status_val not in AttendanceStatus.values:
                    raise CommandError(f"Fila {i}: status inválido '{status_val}'.")

                if session_id:
                    sess_id = session_id
                else:
                    try:
                        cs_id = int(row[cs_field])
                        date_str = row[date_field]
                    except Exception as e:
                        raise CommandError(f"Fila {i}: faltan {cs_field}/{date_field} ({e})")
                    sess, _ = AttendanceSession.objects.get_or_create(
                        course_subject_id=cs_id,
                        date=date_str,
                        defaults={
                            "period_id": None,
                            "block_code": row.get("block_code", "")[:10],
                            "start_time": row.get("start_time") or None,
                            "end_time": row.get("end_time") or None,
                            "planned_students": int(row.get("planned_students") or 0),
                            "notes": row.get("notes", "")[:255],
                        },
                    )
                    sess_id = sess.id

                rec, created_flag = AttendanceRecord.objects.get_or_create(
                    session_id=sess_id,
                    student_id=student_id,
                    defaults={
                        "status": status_val,
                        "minutes_late": minutes_late,
                        "notes": (row.get("notes") or "")[:240],
                    },
                )
                if created_flag:
                    created += 1
                else:
                    changed = False
                    if rec.status != status_val:
                        rec.status = status_val
                        changed = True
                    if rec.minutes_late != minutes_late:
                        rec.minutes_late = minutes_late
                        changed = True
                    if changed:
                        rec.save()
                        updated += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Importación OK. Creados: {created} · Actualizados: {updated} · {timezone.now():%F %T}"
            )
        )
