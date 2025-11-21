from __future__ import annotations

from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver

from models.domain import NotificationTemplate, Notification


@receiver(pre_save, sender=NotificationTemplate)
def _template_autobump_version(sender, instance: NotificationTemplate, **kwargs):
    """
    Si cambian campos relevantes de la plantilla, auto-incrementa 'version'.
    No crea nueva fila; solo incrementa el entero conservando unicidad (code, locale, version).
    """
    if not instance.pk:
        return
    try:
        prev = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        return
    relevant_changed = any(
        getattr(prev, f) != getattr(instance, f)
        for f in ("channel", "subject", "body", "defaults", "is_active")
    )
    if relevant_changed:
        instance.version = (prev.version or 1) + 1


@receiver(post_save, sender=Notification)
def _notification_auto_schedule(sender, instance: Notification, created: bool, **kwargs):
    """
    Si la notificación recién creada no trae 'scheduled_at', la programamos 'now' por defecto.
    (No despacha; sólo facilita filtros por programadas).
    """
    if created and instance.scheduled_at is None:
        sender.objects.filter(pk=instance.pk).update(scheduled_at=instance.created_at)
