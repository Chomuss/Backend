from __future__ import annotations

from django.db import transaction
from django.db.models.signals import post_save, post_delete, pre_save
from django.dispatch import receiver
from django.utils import timezone

from domain import Book, BookCopy, Loan


def _refresh_book_caches(book_id: int):
    """Recalcula caches de copias para un libro."""
    from domain import BookCopy 
    total = BookCopy.objects.filter(book_id=book_id).count()
    avail = BookCopy.objects.filter(book_id=book_id, status="AVAILABLE").count()
    Book.objects.filter(id=book_id).update(
        copies_total_cache=total,
        copies_available_cache=avail,
        updated_at=timezone.now(),
    )


@receiver(post_save, sender=BookCopy)
@receiver(post_delete, sender=BookCopy)
def copies_changed_refresh_book(sender, instance: BookCopy, **kwargs):
    transaction.on_commit(lambda: _refresh_book_caches(instance.book_id))


@receiver(pre_save, sender=Loan)
def loan_pre_save_sync_copy(sender, instance: Loan, **kwargs):
    """
    Antes de guardar: si cambia el estado de Loan, actualizamos el estado de la copia.
    ACTIVE -> copy LOANED
    RETURNED -> copy AVAILABLE
    LOST -> copy LOST
    """
    if not instance.copy_id:
        return
    try:
        old = Loan.objects.get(pk=instance.pk)
        prev = old.status
    except Loan.DoesNotExist:
        prev = None

    new = instance.status
    if new == prev:
        return

    def _apply():
        if new == "ACTIVE":
            BookCopy.objects.filter(id=instance.copy_id).update(status="LOANED", updated_at=timezone.now())
        elif new == "RETURNED":
            has_active = Loan.objects.filter(copy_id=instance.copy_id, status="ACTIVE").exclude(pk=instance.pk).exists()
            if not has_active:
                BookCopy.objects.filter(id=instance.copy_id).update(status="AVAILABLE", updated_at=timezone.now())
        elif new == "LOST":
            BookCopy.objects.filter(id=instance.copy_id).update(status="LOST", updated_at=timezone.now())
        _refresh_book_caches(instance.book_id)

    transaction.on_commit(_apply)
