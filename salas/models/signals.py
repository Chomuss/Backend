from __future__ import annotations

from django.db.models.signals import post_save, pre_save, post_delete
from django.dispatch import receiver

from ..models.domain import Space, SpaceLayout


@receiver(pre_save, sender=Space)
def normalize_space_code(sender, instance: Space, **kwargs):
    """Normaliza code y quita espacios accidentales."""
    if instance.code:
        instance.code = instance.code.strip().upper()


@receiver(post_save, sender=SpaceLayout)
def ensure_single_default_layout(sender, instance: SpaceLayout, created, **kwargs):
    """
    Garantiza que exista solo un layout por defecto por espacio.
    Si marcamos este como default=True, los demás pasan a False.
    """
    if instance.is_default:
        SpaceLayout.objects.filter(space=instance.space).exclude(id=instance.id).update(is_default=False)


@receiver(post_delete, sender=SpaceLayout)
def fallback_default_layout(sender, instance: SpaceLayout, **kwargs):
    """
    Si eliminamos el layout por defecto, intenta asignar alguno como default.
    (No es crítico; se hace best-effort).
    """
    try:
        has_default = SpaceLayout.objects.filter(space=instance.space, is_default=True).exists()
        if not has_default:
            first = SpaceLayout.objects.filter(space=instance.space).order_by("id").first()
            if first:
                first.is_default = True
                first.save(update_fields=["is_default"])
    except Exception:
        pass
