from __future__ import annotations

import json
import socket
import sys
from typing import Any, Dict, List

from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from ...models.domain import (
    FeatureFlag,
    SystemSetting,
    MaintenanceWindow,
    ApiToken,
    CoreLock,
)

class Command(BaseCommand):
    help = "Ejecuta un healthcheck de Core: DB, cache, migraciones, settings, mantenimiento, tokens, locks, flags."

    def add_arguments(self, parser):
        parser.add_argument(
            "--checks",
            default="all",
            help="Comma-list: all|db|cache|migrations|settings|maintenance|tokens|locks|flags",
        )
        parser.add_argument("--json", action="store_true", help="Salida en JSON.")
        parser.add_argument("--fail-warn", action="store_true", help="Retorna exit code 1 si hay warnings.")

    def handle(self, *args, **opts):
        checks = set([c.strip() for c in (opts["checks"] or "all").split(",")])
        if "all" in checks:
            checks = {"db", "cache", "migrations", "settings", "maintenance", "tokens", "locks", "flags"}

        report: Dict[str, Any] = {
            "host": socket.gethostname(),
            "timestamp": timezone.now().isoformat(),
            "ok": True,
            "warnings": [],
            "details": {},
        }

        # DB
        if "db" in checks:
            try:
                with connection.cursor() as cur:
                    cur.execute("SELECT 1")
                    cur.fetchone()
                report["details"]["db"] = {"ok": True}
            except Exception as e:
                report["ok"] = False
                report["details"]["db"] = {"ok": False, "error": str(e)}

        # Cache
        if "cache" in checks:
            try:
                cache.set("core:__hc__", "ok", 10)
                v = cache.get("core:__hc__")
                cache.delete("core:__hc__")
                ok = v == "ok"
                if not ok:
                    report["warnings"].append("Cache miss (no backend o configuración incorrecta).")
                report["details"]["cache"] = {"ok": ok}
            except Exception as e:
                report["ok"] = False
                report["details"]["cache"] = {"ok": False, "error": str(e)}

        # Migraciones pendientes
        if "migrations" in checks:
            try:
                executor = MigrationExecutor(connection)
                plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
                pending = bool(plan)
                if pending:
                    report["warnings"].append("Existen migraciones pendientes.")
                report["details"]["migrations"] = {"ok": not pending, "pending": pending}
            except Exception as e:
                report["ok"] = False
                report["details"]["migrations"] = {"ok": False, "error": str(e)}

        # Settings mínimos
        if "settings" in checks:
            required = ["CORE_ALERT_EMAILS", "CORE_MAINTENANCE_SCOPE_DEFAULT"]
            missing: List[str] = []
            for key in required:
                if not SystemSetting.objects.filter(key=key, is_deleted=False).exists():
                    missing.append(key)
            if missing:
                report["warnings"].append(f"Faltan SystemSettings: {', '.join(missing)}")
            report["details"]["settings"] = {"ok": not missing, "missing": missing}

        # Ventanas de mantenimiento activas ahora
        if "maintenance" in checks:
            now = timezone.now()
            active = MaintenanceWindow.objects.filter(
                is_deleted=False, starts_at__lte=now, ends_at__gte=now
            ).values("id", "scope", "starts_at", "ends_at", "reason")
            report["details"]["maintenance"] = {"ok": True, "active": list(active)}

        # Tokens expirando / expirados activos
        if "tokens" in checks:
            now = timezone.now()
            expired_active = ApiToken.objects.filter(
                is_deleted=False, is_active=True, expires_at__isnull=False, expires_at__lt=now
            ).count()
            report["details"]["tokens"] = {"ok": expired_active == 0, "expired_active": expired_active}
            if expired_active:
                report["warnings"].append(f"Hay {expired_active} ApiTokens activos pero expirados.")

        # Locks obsoletos
        if "locks" in checks:
            stale = 0
            now = timezone.now()
            for lock in CoreLock.objects.all():
                if lock.acquired_at <= now - timezone.timedelta(seconds=lock.ttl_seconds):
                    stale += 1
            report["details"]["locks"] = {"ok": True, "stale": stale}
            if stale:
                report["warnings"].append(f"{stale} CoreLocks obsoletos (considera purgarlos).")

        # Flags fuera de ventana
        if "flags" in checks:
            now = timezone.now()
            out_of_window = FeatureFlag.objects.filter(
                is_enabled=True, ends_at__isnull=False, ends_at__lt=now
            ).count()
            report["details"]["flags"] = {"ok": out_of_window == 0, "enabled_out_of_window": out_of_window}
            if out_of_window:
                report["warnings"].append(f"{out_of_window} FeatureFlags activos fuera de ventana.")

        if opts["json"]:
            self.stdout.write(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            self.stdout.write(self.style.NOTICE(f"[CORE] Healthcheck @ {report['timestamp']} on {report['host']}"))
            for k, v in report["details"].items():
                ok = v.get("ok", True)
                msg = f" - {k}: {'OK' if ok else 'FAIL'}"
                self.stdout.write(self.style.SUCCESS(msg) if ok else self.style.ERROR(msg))
            if report["warnings"]:
                self.stdout.write(self.style.WARNING("Warnings:"))
                for w in report["warnings"]:
                    self.stdout.write(self.style.WARNING(f"  • {w}"))

        exit_code = 0
        if not report["ok"]:
            exit_code = 1
        elif report["warnings"] and opts["fail-warn"]:
            exit_code = 1
        sys.exit(exit_code)
