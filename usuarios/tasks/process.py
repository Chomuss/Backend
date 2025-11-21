from __future__ import annotations

from typing import TYPE_CHECKING, Type, cast

from celery import shared_task
from django.contrib.auth import get_user_model
from django.utils import timezone

from ..models.choices import AccountStatus
from ..services import commands as cmd

if TYPE_CHECKING:
    from ..models.domain import User as UserModel

User: "Type[UserModel]" = cast("Type[UserModel]", get_user_model())


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
    rate_limit="10/m",
)


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
    rate_limit="10/m",
)
def deactivate_stale_invited_users_task(days: int = 30) -> int:
    """
    Desactiva usuarios con estado INVITED que no activaron en 'days' días.
    """
    cutoff = timezone.now() - timezone.timedelta(days=days)
    qs = User.objects.filter(
        account_status=AccountStatus.INVITED,
        date_joined__lt=cutoff,
        is_active=True,
    ).only("id")
    updated = 0
    for u in qs.iterator():
        try:
            cmd.change_account_status(u.id, new_status=AccountStatus.DEACTIVATED, ctx=None)
            updated += 1
        except Exception:
            continue
    return updated


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
    rate_limit="30/m",
)
def sync_user_groups_task(user_id: int, strict: bool = False) -> None:
    """
    Recalcula y sincroniza grupos del usuario a partir de flags/área.
    """
    u = User.objects.get(pk=user_id)
    cmd.set_roles(
        user_id=u.id,
        is_teacher=u.is_teacher,
        is_guardian=u.is_guardian,
        is_staff_aux=u.is_staff_aux,
        staff_area=u.staff_area,
        strict_groups=strict,
        ctx=None,
    )


@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
    rate_limit="10/m",
)
def purge_unverified_users_task(days: int = 90) -> int:
    """
    Elimina o desactiva definitivamente cuentas que nunca verificaron email en 'days' días.
    Política conservadora: desactiva y marca status=DEACTIVATED (no borra).
    """
    cutoff = timezone.now() - timezone.timedelta(days=days)
    qs = User.objects.filter(
        account_status=AccountStatus.PENDING_VERIFICATION,
        date_joined__lt=cutoff,
        is_active=True,
    ).only("id")
    n = 0
    for u in qs.iterator():
        try:
            cmd.change_account_status(u.id, new_status=AccountStatus.DEACTIVATED, ctx=None)
            n += 1
        except Exception:
            continue
    return n
