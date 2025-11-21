from __future__ import annotations

import logging
from datetime import timedelta
from typing import List

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from ..models.domain import MaintenanceWindow, ApiToken, BannerMessage, SystemSetting

logger = logging.getLogger(__name__)

try:
    from celery import shared_task
except Exception: 
    def shared_task(*dargs, **dkwargs):
        def deco(func):
            return func
        return deco


def _admin_emails() -> List[str]:
    """
    Obtiene correos destino desde SystemSetting key='CORE_ALERT_EMAILS' (LIST o STRING),
    con fallback a settings.ADMINS.
    """
    try:
        s = SystemSetting.objects.filter(key="CORE_ALERT_EMAILS").first()
        if s and s.value:
            if isinstance(s.value, list):
                return [str(x) for x in s.value if x]
            if isinstance(s.value, str):
                return [s.value]
    except Exception:
        pass
    return [e for _, e in getattr(settings, "ADMINS", [])]


def _maybe_email(subject: str, body: str):
    recipients = _admin_emails()
    if not recipients:
        logger.warning("[CORE][ALERTS] No hay destinatarios de alerta. Mensaje: %s", subject)
        logger.info("[CORE][ALERTS]\n%s\n%s", subject, body)
        return
    try:
        send_mail(subject, body, getattr(settings, "DEFAULT_FROM_EMAIL", None), recipients, fail_silently=True)
        logger.info("[CORE][ALERTS] Enviada alerta a %d destinatarios.", len(recipients))
    except Exception as e:
        logger.error("[CORE][ALERTS] Error enviando email: %s", e)
        logger.info("[CORE][ALERTS]\n%s\n%s", subject, body)


@shared_task(name="core.alerts.upcoming_maintenance")
def send_upcoming_maintenance_alerts(days_ahead: int = 7):
    """
    Alerta de mantenimientos que comienzan dentro de N días.
    """
    now = timezone.now()
    until = now + timedelta(days=days_ahead)
    qs = MaintenanceWindow.objects.filter(starts_at__gt=now, starts_at__lte=until, is_deleted=False)
    if not qs.exists():
        return {"ok": True, "count": 0}
    lines = []
    for m in qs.order_by("starts_at"):
        lines.append(f"- #{m.id} {m.scope} desde {m.starts_at:%Y-%m-%d %H:%M} hasta {m.ends_at:%Y-%m-%d %H:%M} · {m.reason or '-'}")
    subject = f"[CORE] Mantenimientos próximos (≤ {days_ahead} días)"
    body = "\n".join(lines)
    _maybe_email(subject, body)
    return {"ok": True, "count": qs.count()}


@shared_task(name="core.alerts.expiring_tokens")
def send_token_expiry_alerts(days_ahead: int = 14):
    """
    Alerta de tokens que expiran pronto.
    """
    now = timezone.now()
    until = now + timedelta(days=days_ahead)
    qs = ApiToken.objects.filter(is_deleted=False, is_active=True, expires_at__isnull=False, expires_at__lte=until)
    if not qs.exists():
        return {"ok": True, "count": 0}
    lines = [f"- #{t.id} {t.name} (scope={t.scope}) expira {t.expires_at:%Y-%m-%d}" for t in qs.order_by("expires_at")]
    _maybe_email(f"[CORE] Tokens por expirar (≤ {days_ahead} días)", "\n".join(lines))
    return {"ok": True, "count": qs.count()}


@shared_task(name="core.alerts.banner_window_notifications")
def send_banner_window_alerts(days_ahead: int = 3):
    """
    Informativo: banners que parten pronto (o que han terminado recientemente).
    """
    now = timezone.now()
    soon = now + timedelta(days=days_ahead)
    starting = BannerMessage.objects.filter(is_deleted=False, starts_at__gt=now, starts_at__lte=soon)
    ended = BannerMessage.objects.filter(is_deleted=False, ends_at__gt=now - timedelta(days=1), ends_at__lte=now)
    if not starting.exists() and not ended.exists():
        return {"ok": True, "starting": 0, "ended": 0}

    lines = []
    if starting.exists():
        lines.append("Banners que inician pronto:")
        for b in starting.order_by("starts_at"):
            lines.append(f"- #{b.id} [{b.level}] {b.title} desde {b.starts_at:%Y-%m-%d %H:%M}")
    if ended.exists():
        lines.append("")
        lines.append("Banners que acaban de finalizar:")
        for b in ended.order_by("ends_at"):
            lines.append(f"- #{b.id} [{b.level}] {b.title} terminó {b.ends_at:%Y-%m-%d %H:%M}")

    _maybe_email(f"[CORE] Ventanas de banners (±{days_ahead} días)", "\n".join(lines))
    return {"ok": True, "starting": starting.count(), "ended": ended.count()}
