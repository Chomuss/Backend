from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from ...tasks.process import auto_assign_rooms, sync_teachers_from_assignments, repair_block_minutes


class Command(BaseCommand):
    help = "Reconstruye aspectos del horario: normaliza minutos de bloques, sincroniza docentes desde asignaciones y autoasigna salas."

    def add_arguments(self, parser):
        parser.add_argument("--period", type=int, required=True, help="ID del período a procesar")
        parser.add_argument("--no-assign-rooms", action="store_true", help="Omitir auto-asignación de salas")
        parser.add_argument("--no-sync-teachers", action="store_true", help="Omitir sincronización de docentes")
        parser.add_argument("--no-repair-blocks", action="store_true", help="Omitir normalización de minutos")

    def handle(self, *args, **opts):
        period_id = opts["period"]
        if not isinstance(period_id, int) or period_id <= 0:
            raise CommandError("--period debe ser un entero > 0")

        if not opts["no-repair-blocks"]:
            repair_block_minutes()
            self.stdout.write(self.style.SUCCESS("OK: minutos de bloques normalizados."))

        if not opts["no-sync-teachers"]:
            sync_teachers_from_assignments(period_id=period_id)
            self.stdout.write(self.style.SUCCESS(f"OK: docentes sincronizados para período {period_id}."))

        if not opts["no-assign-rooms"]:
            auto_assign_rooms(period_id=period_id)
            self.stdout.write(self.style.SUCCESS(f"OK: salas autoasignadas para período {period_id}."))

        self.stdout.write(self.style.SUCCESS("Rebuild terminado."))
