from __future__ import annotations

from typing import Optional, TYPE_CHECKING, Type, cast
from urllib.parse import urlencode, urljoin

from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.utils import timezone

if TYPE_CHECKING:
    from ..models.domain import User as UserModel

User: "Type[UserModel]" = cast("Type[UserModel]", get_user_model())


# =========================
# Helpers internos
# =========================
def _frontend_base_url() -> str:
    base = (
        getattr(settings, "FRONTEND_BASE_URL", None)
        or getattr(settings, "SITE_BASE_URL", None)
        or "/"
    )
    return base.rstrip("/") + "/"


def _build_link(path: str, *, params: dict[str, str] | None = None, base_url: Optional[str] = None) -> str:
    base = (base_url or _frontend_base_url()).rstrip("/") + "/"
    url = urljoin(base, path.lstrip("/"))
    if params:
        return f"{url}?{urlencode(params)}"
    return url


def _send_mail_safe(subject: str, message: str, to_email: str) -> None:
    send_mail(
        subject=subject,
        message=message,
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@sis-escolar.local"),
        recipient_list=[to_email],
        fail_silently=False,
    )


# =========================
# Tareas de notificación
# =========================
@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=5,
    rate_limit="20/m",
    acks_late=True,
)
def send_invitation_email_task(user_id: int, uidb64: str, token: str, base_url: Optional[str] = None) -> None:
    """
    Email de invitación. Frontend: /auth/accept-invite?uidb64=..&token=..
    """
    user: UserModel = User.objects.get(pk=user_id)
    if not user.email:
        return
    link = _build_link("/auth/accept-invite", params={"uidb64": uidb64, "token": token}, base_url=base_url)
    subject = getattr(settings, "PROJECT_NAME", "Sis-Escolar") + " — Invitación"
    msg = (
        f"Hola {user.get_full_name() or user.username},\n\n"
        f"Has sido invitado a {getattr(settings, 'PROJECT_NAME', 'Sis-Escolar')}.\n"
        f"Activa tu cuenta aquí:\n{link}\n\n"
        "Si no esperabas este correo, ignóralo."
    )
    _send_mail_safe(subject, msg, user.email)


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=5,
    rate_limit="20/m",
    acks_late=True,
)
def send_password_reset_email_task(user_id: int, uidb64: str, token: str, base_url: Optional[str] = None) -> None:
    """
    Email de restablecimiento. Frontend: /auth/reset-password?uidb64=..&token=..
    """
    user: UserModel = User.objects.get(pk=user_id)
    if not user.email:
        return
    link = _build_link("/auth/reset-password", params={"uidb64": uidb64, "token": token}, base_url=base_url)
    subject = getattr(settings, "PROJECT_NAME", "Sis-Escolar") + " — Restablecer contraseña"
    msg = (
        f"Hola {user.get_full_name() or user.username},\n\n"
        f"Puedes restablecer tu contraseña usando este enlace:\n{link}\n\n"
        "Si no solicitaste este cambio, ignora este mensaje."
    )
    _send_mail_safe(subject, msg, user.email)


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=5,
    rate_limit="20/m",
    acks_late=True,
)
def send_verification_email_task(user_id: int, uidb64: str, token: str, base_url: Optional[str] = None) -> None:
    """
    Email de verificación. Frontend: /auth/verify?uidb64=..&token=..
    """
    user: UserModel = User.objects.get(pk=user_id)
    if not user.email:
        return
    link = _build_link("/auth/verify", params={"uidb64": uidb64, "token": token}, base_url=base_url)
    subject = getattr(settings, "PROJECT_NAME", "Sis-Escolar") + " — Verifica tu cuenta"
    msg = (
        f"Hola {user.get_full_name() or user.username},\n\n"
        f"Verifica tu cuenta haciendo clic en el siguiente enlace:\n{link}\n\n"
        "Si no creaste una cuenta, ignora este mensaje."
    )
    _send_mail_safe(subject, msg, user.email)


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=5,
    rate_limit="30/m",
    acks_late=True,
)
def send_security_alert_email_task(user_id: int, event: str, ip: str | None = None, user_agent: str | None = None) -> None:
    """
    Alerta de seguridad: inicio de sesión desde nuevo dispositivo, bloqueo, cambio de 2FA, etc.
    event: slug corto, ej. 'login_new_device', 'account_locked', 'password_changed'.
    """
    user: UserModel = User.objects.get(pk=user_id)
    if not user.email:
        return
    subject = getattr(settings, "PROJECT_NAME", "Sis-Escolar") + " — Alerta de seguridad"
    ua = f"\nUser-Agent: {user_agent}" if user_agent else ""
    ipt = f"\nIP: {ip}" if ip else ""
    msg = (
        f"Hola {user.get_full_name() or user.username},\n\n"
        f"Detectamos el evento: {event} en tu cuenta el {timezone.now().astimezone().isoformat()}."
        f"{ipt}{ua}\n\nSi no reconoces esta actividad, cambia tu contraseña."
    )
    _send_mail_safe(subject, msg, user.email)