from __future__ import annotations

from pathlib import Path
from shutil import copyfile

from django.core.management.base import BaseCommand, CommandError

from ...tasks.export import (
    export_by_teacher,
    export_by_room,
    export_by_course_subject,
    export_full_period,
)


class Command(BaseCommand):
    help = "Exporta horario a CSV (por docente, sala, curso-asignatura o período completo)."

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--teacher", type=int, help="Exportar por docente_id")
        group.add_argument("--room", type=int, help="Exportar por room_id")
        group.add_argument("--course-subject", type=int, help="Exportar por course_subject_id")
        group.add_argument("--period", type=int, help="Exportar horario completo del período")

        parser.add_argument("--period-filter", type=int, help="Filtrar por período (para teacher/room/cs)")
        parser.add_argument("--out", help="Ruta de salida opcional; si se omite, se deja en MEDIA_ROOT/exports/horarios")

    def handle(self, *args, **opts):
        out_path: str
        if opts.get("teacher"):
            out_path = export_by_teacher(teacher_id=opts["teacher"], period_id=opts.get("period_filter"))
        elif opts.get("room"):
            out_path = export_by_room(room_id=opts["room"], period_id=opts.get("period_filter"))
        elif opts.get("course_subject"):
            out_path = export_by_course_subject(course_subject_id=opts["course_subject"], period_id=opts.get("period_filter"))
        elif opts.get("period"):
            out_path = export_full_period(period_id=opts["period"])
        else:
            raise CommandError("Debes indicar uno de --teacher, --room, --course-subject, --period")

        self.stdout.write(self.style.SUCCESS(f"Archivo generado: {out_path}"))

        if opts.get("out"):
            dst = Path(opts["out"]).expanduser().resolve()
            dst.parent.mkdir(parents=True, exist_ok=True)
            copyfile(out_path, dst)
            self.stdout.write(self.style.SUCCESS(f"Copiado a: {dst}"))
