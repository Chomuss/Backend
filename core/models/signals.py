from __future__ import annotations

import logging
from typing import Iterable

from django.core.cache import cache
from django.db.models.signals import pre_save, post_save, post_delete
from django.dispatch import receiver
from django.utils.text import slugify

from domain import (
    FeatureFlag,
    SystemSetting,
    BannerMessage,
    MaintenanceWindow,
    ApiToken,
    FF_ENVIRONMENTS,
)

logger = logging.getLogger(__name__)

CACHE_KEYS = {
    "settings": "core:settings",
    "featureflags": "core:featureflags",
    "banners": "core:banners",
    "maintenance": "core:maintenance_active",
    **{f"ff:{env}": f"core:featureflags:{env}" for env in FF_ENVIRONMENTS},
}

def _bust(keys: Iterable[str]):
    for k in keys:
        try:
            cache.delete(k)
        except Exception:
            pass


# -------------------------------
# SystemSetting
# -------------------------------
@receiver(pre_save, sender=SystemSetting)
def setting_presave_normalize(sender, instance: SystemSetting, **kwargs):
    if instance.key:
        instance.key = instance.key.strip()

@receiver(post_save, sender=SystemSetting)
@receiver(post_delete, sender=SystemSetting)
def setting_cache_bust(sender, instance: SystemSetting, **kwargs):
    _bust([CACHE_KEYS["settings"]])
    logger.info("[CORE] Invalida caché de settings por cambio en '%s'", instance.key)


# -------------------------------
# FeatureFlag
# -------------------------------
@receiver(pre_save, sender=FeatureFlag)
def featureflag_presave_normalize(sender, instance: FeatureFlag, **kwargs):
    if instance.slug:
        instance.slug = slugify(instance.slug)[:64]
    if instance.environment and instance.environment not in FF_ENVIRONMENTS:
        logger.warning("[CORE] environment no estándar para flag '%s': %s", instance.slug, instance.environment)

@receiver(post_save, sender=FeatureFlag)
@receiver(post_delete, sender=FeatureFlag)
def featureflag_cache_bust(sender, instance: FeatureFlag, **kwargs):
    _bust([CACHE_KEYS["featureflags"], CACHE_KEYS.get(f"ff:{instance.environment}", "")])
    logger.info("[CORE] Invalida caché de featureflags por cambio en '%s' (%s)", instance.slug, instance.environment)


# -------------------------------
# BannerMessage
# -------------------------------
@receiver(post_save, sender=BannerMessage)
@receiver(post_delete, sender=BannerMessage)
def banner_cache_bust(sender, instance: BannerMessage, **kwargs):
    _bust([CACHE_KEYS["banners"]])
    logger.info("[CORE] Invalida caché de banners por cambio en #%s", instance.id)


# -------------------------------
# MaintenanceWindow
# -------------------------------
@receiver(post_save, sender=MaintenanceWindow)
@receiver(post_delete, sender=MaintenanceWindow)
def maintenance_cache_bust(sender, instance: MaintenanceWindow, **kwargs):
    _bust([CACHE_KEYS["maintenance"]])
    logger.info("[CORE] Invalida caché de mantenimiento por cambio en #%s", instance.id)


# -------------------------------
# ApiToken
# -------------------------------
@receiver(pre_save, sender=ApiToken)
def apitoken_presave_last4(sender, instance: ApiToken, **kwargs):
    if not instance.last4:
        if instance.key_hash and len(instance.key_hash) >= 8:
            instance.last4 = instance.key_hash[-8:]
        elif instance.key_hash:
            instance.last4 = instance.key_hash[-4:]
