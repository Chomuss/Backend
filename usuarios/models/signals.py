from __future__ import annotations

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from ..services.validators import smart_title, normalize_email, normalize_rut
from .domain import Profile, User
from .choices import AccountStatus


@receiver(pre_save, sender=User)
def _pre_user_normalize(sender, instance: User, **kwargs):
    if instance.first_name:
        instance.first_name = smart_title(instance.first_name)
    if instance.last_name:
        instance.last_name = smart_title(instance.last_name)

    # Email y RUT normalizados
    if instance.email:
        instance.email = normalize_email(instance.email) or ""
    if instance.rut:
        instance.rut = normalize_rut(instance.rut) or ""

    if instance.account_status in (AccountStatus.SUSPENDED, AccountStatus.LOCKED, AccountStatus.DEACTIVATED):
        instance.is_active = False
    elif instance.account_status in (AccountStatus.ACTIVE, AccountStatus.INVITED):
        instance.is_active = True


@receiver(post_save, sender=User)
def _post_user_ensure_profile(sender, instance: User, created: bool, **kwargs):
    if created:
        Profile.objects.get_or_create(user=instance)
