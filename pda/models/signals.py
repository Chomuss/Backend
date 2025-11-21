from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from ..models.domain import Device, UserPreference, Shortcut, FeedRead

User = get_user_model()


@receiver(post_delete, sender=User)
def pda_cleanup_on_user_delete(sender, instance, **kwargs):
    """
    Al eliminar un usuario:
    - Soft delete de sus dispositivos y shortcuts.
    - Eliminación de sus lecturas del feed.
    - Preferencias: soft delete si tu modelo lo soporta; si no, delete().
    """
    now = timezone.now()

    try:
        Device.objects.filter(user_id=instance.id, is_deleted=False).update(
            is_deleted=True, deleted_at=now
        )
    except Exception:
        pass

    try:
        Shortcut.objects.filter(user_id=instance.id, is_deleted=False).update(
            is_deleted=True, deleted_at=now
        )
    except Exception:
        pass

    try:
        updated = UserPreference.objects.filter(user_id=instance.id)
        if hasattr(UserPreference, "is_deleted"):
            updated.update(is_deleted=True, deleted_at=now)
        else:
            updated.delete()
    except Exception:
        pass

    try:
        FeedRead.objects.filter(user_id=instance.id).delete()
    except Exception:
        pass
