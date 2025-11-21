from __future__ import annotations

from typing import List

from django.core.management.base import BaseCommand, CommandError

from ...services import commands as cmd
from ...tasks import process as proc


class Command(BaseCommand):
    help = "Renderiza documentos. Si no se pasan IDs, reintenta pendientes/fallidos (lote)."

    def add_arguments(self, parser):
        parser.add_argument("ids", nargs="*", type=int, help="IDs de documentos a renderizar explícitamente.")
        parser.add_argument("--limit", type=int, default=50, help="Límite para re_render_pending (si no hay IDs).")
        parser.add_argument("--owner", type=str, default="cli", help="Identificador del worker/owner del lock.")
        parser.add_argument("--no-snapshot", action="store_true", help="No crear versión al renderizar.")

    def handle(self, *args, **opts):
        ids: List[int] = opts["ids"]
        limit: int = opts["limit"]
        owner: str = opts["owner"]
        snapshot: bool = not bool(opts.get("no_snapshot"))

        if ids:
            ok, err = 0, 0
            for did in ids:
                self.stdout.write(f"- render doc #{did}…")
                res = cmd.render_document(document_id=did, suggested_name=None, snapshot=snapshot)
                if not res.ok:
                    err += 1
                    self.stderr.write(self.style.ERROR(f"  ✖ {res.detail or 'Error'}"))
                else:
                    ok += 1
                    self.stdout.write(self.style.SUCCESS("  ✓ ok"))
            self.stdout.write(self.style.SUCCESS(f"OK • rendered={ok} failed={err}"))
            return

        out = proc.re_render_pending(limit=limit, owner=owner)
        if not out.get("ok"):
            raise CommandError(out.get("detail", "Fallo re_render_pending"))
        self.stdout.write(self.style.SUCCESS(f"OK • rendered={out.get('rendered')} failed={out.get('failed')}"))
