from __future__ import annotations

import hashlib
import sys
from typing import Optional

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from ...models.domain import ApiToken

def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

class Command(BaseCommand):
    help = "Rota o crea ApiTokens (solo almacena hash)."

    def add_arguments(self, parser):
        subparsers = parser.add_subparsers(dest="cmd")
        sp_exp = subparsers.add_parser("deactivate-expired", help="Desactiva tokens expirados")
        sp_rot = subparsers.add_parser("rotate", help="Actualiza hash de un token existente")
        sp_rot.add_argument("--id", type=int, required=True, help="ID del token a rotar")
        sp_rot.add_argument("--new-key", required=True, help="Nuevo secreto (solo para hacer hash)")
        sp_rot.add_argument("--expires-in-days", type=int, default=None, help="Nueva expiración relativa")
        sp_new = subparsers.add_parser("create", help="Crea un token nuevo (almacenando hash)")
        sp_new.add_argument("--name", required=True)
        sp_new.add_argument("--scope", default="INTERNAL")
        sp_new.add_argument("--key", required=True, help="Secreto del token (solo para hacer hash)")
        sp_new.add_argument("--expires-in-days", type=int, default=None)

    def handle(self, *args, **opts):
        cmd = opts.get("cmd")
        if not cmd:
            raise CommandError("Debe indicar un subcomando: deactivate-expired | rotate | create")

        if cmd == "deactivate-expired":
            now = timezone.now()
            n = ApiToken.objects.filter(
                is_deleted=False, is_active=True, expires_at__isnull=False, expires_at__lt=now
            ).update(is_active=False)
            self.stdout.write(self.style.SUCCESS(f"Desactivados {n} tokens expirados."))
            return

        if cmd == "rotate":
            token_id = opts["id"]
            new_key = opts["new-key"]
            try:
                tok = ApiToken.objects.get(id=token_id, is_deleted=False)
            except ApiToken.DoesNotExist:
                raise CommandError("ApiToken no encontrado.")

            tok.key_hash = _hash_token(new_key)
            tok.last4 = new_key[-8:] if len(new_key) >= 8 else new_key[-4:]
            exp_days: Optional[int] = opts.get("expires_in_days")
            if exp_days is not None:
                tok.expires_at = timezone.now() + timezone.timedelta(days=int(exp_days))
            tok.is_active = True
            tok.save(update_fields=["key_hash", "last4", "expires_at", "is_active", "updated_at"])
            self.stdout.write(self.style.SUCCESS(f"Token #{tok.id} rotado correctamente."))
            return

        if cmd == "create":
            name = opts["name"]
            scope = opts["scope"]
            key = opts["key"]
            exp_days: Optional[int] = opts.get("expires_in_days")
            exp = timezone.now() + timezone.timedelta(days=int(exp_days)) if exp_days is not None else None

            tok = ApiToken.objects.create(
                name=name,
                scope=scope,
                key_hash=_hash_token(key),
                last4=(key[-8:] if len(key) >= 8 else key[-4:]),
                is_active=True,
                expires_at=exp,
            )
            self.stdout.write(self.style.SUCCESS(f"Creado ApiToken #{tok.id} (last4={tok.last4})."))
            self.stdout.write(self.style.WARNING("El secreto NO se almacena; conserva el valor ingresado de forma segura."))
            return
