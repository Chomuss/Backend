from __future__ import annotations

import logging
from datetime import timedelta
from typing import Iterable

from django.conf import settings
from django.core.mail import send_mail 
from django.utils import timezone

try:
    from celery import shared_task
except Exception:
    def shared_task(*d, **k):
        def deco(fn): return fn
        return deco

from ..models.domain import Loan, Reservation, Reader
from ..services import queries as q

logger = logging.getLogger(__name__)


def _fmt_dt(d):
    if not d:
        return "-"
    try:
        return timezone.localtime(d).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(d)


def _send_mail_safely(subject: str, body: str, to: Iterable[str]) -> None:
    if not to:
        logger.info("[BIBLIO][ALERT] No recipients configured, skipping email.")
        return
    try:
        send_mail(subject, body, getattr(settings, "DEFAULT_FROM_EMAIL", None), list(to), fail_silently=True)
    except Exception as e:
        logger.warning("[BIBLIO][ALERT] Email send failed: %s", e)


@shared_task
def daily_alerts() -> dict:
    """
    Enviar resumen diario:
      - Préstamos vencidos
      - Reservas por vencer hoy
      - Lectores con deuda
    """
    today = timezone.localdate()
    overdue = q.get_overdue_loans()
    expiring = Reservation.objects.filter(status__in=("PENDING", "READY"), expires_at__date=today).select_related("book", "reader")
    debtors = q.get_debtors(min_balance=getattr(settings, "BIBLIO_ALERT_MIN_DEBT", 0))

    subject = f"[Biblio] Resumen diario {today:%Y-%m-%d}"
    lines = ["== Préstamos vencidos =="]
    for lo in overdue[:200]:
        lines.append(f"- Loan#{lo.id} · {lo.book.title} · lector={lo.reader.full_name} · due={lo.due_date}")

    lines.append("\n== Reservas que expiran hoy ==")
    for r in expiring[:200]:
        lines.append(f"- Resv#{r.id} · {r.book.title} · lector={r.reader.full_name} · expira={_fmt_dt(r.expires_at)}")

    lines.append("\n== Lectores con deuda ==")
    for rd in debtors[:200]:
        lines.append(f"- {rd.full_name} · saldo=${rd.fines_balance}")

    body = "\n".join(lines)

    recipients = getattr(settings, "BIBLIO_ALERTS_TO", [])
    _send_mail_safely(subject, body, recipients)
    logger.info("[BIBLIO][ALERT] Daily digest sent to %s", recipients)
    return {"overdue": len(overdue), "expiring": expiring.count(), "debtors": len(debtors)}


@shared_task
def weekly_alerts() -> dict:
    """
    Resumen semanal:
      - Totales de atrasos
      - Top 10 libros más prestados (últimos 30 días)
    """
    today = timezone.localdate()
    week_ago = today - timedelta(days=7)
    month_ago = today - timedelta(days=30)

    overdue = q.get_overdue_loans()
    top = q.get_top_books(since=month_ago)

    subject = f"[Biblio] Resumen semanal {today:%Y-%m-%d}"
    lines = [f"== Resumen atrasos (al {today:%Y-%m-%d}) ==", f"Total atrasados: {len(overdue)}"]
    lines.append("\n== Top libros (30 días) ==")
    for i, row in enumerate(top[:10], start=1):
        lines.append(f"{i}. {row['book'].title} · préstamos={row['loans']}")

    body = "\n".join(lines)
    recipients = getattr(settings, "BIBLIO_ALERTS_TO", [])
    _send_mail_safely(subject, body, recipients)
    logger.info("[BIBLIO][ALERT] Weekly digest sent to %s", recipients)
    return {"overdue": len(overdue), "top": len(top)}
