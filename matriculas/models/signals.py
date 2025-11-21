from __future__ import annotations

from typing import Optional

from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.utils.timezone import localdate

from academico.models import Course
from ..models.domain import Enrollment, EnrollmentMovement


# =========================================
# Utilidades
# =========================================
def _update_course_active_count(course_id: Optional[int]) -> None:
    """
    Actualiza Course.students_active_count si el campo existe.
    (Diseñado para ser tolerante si el campo no está en el modelo)
    """
    if not course_id:
        return
    try:
        course = Course.objects.get(pk=course_id)
    except Course.DoesNotExist:
        return

    if not hasattr(course, "students_active_count"):
        return

    from django.db.models import Count

    cnt = (
        Enrollment.objects.filter(course_id=course_id, is_active=True)
        .values("course_id")
        .aggregate(c=Count("id"))
        .get("c", 0)
    )
    Course.objects.filter(pk=course_id).update(students_active_count=cnt)


# =========================================
# Enrollment: pre_save
# - Asegura end_date si se inactiva sin fecha
# - Guarda estado previo para detectar transiciones en post_save
# =========================================
@receiver(pre_save, sender=Enrollment)
def enrollment_pre_save(sender, instance: Enrollment, **kwargs):
    if instance.pk:
        try:
            prev = Enrollment.objects.get(pk=instance.pk)
            instance._was_active = prev.is_active 
            instance._prev_end_date = prev.end_date  
            instance._prev_course_id = prev.course_id  
        except Enrollment.DoesNotExist:
            instance._was_active = None  
            instance._prev_end_date = None  
            instance._prev_course_id = None  
    else:
        instance._was_active = None 
        instance._prev_end_date = None  
        instance._prev_course_id = None 

    # Si pasa a inactiva sin fecha de término, fija hoy
    if instance.is_active is False and not instance.end_date:
        instance.end_date = localdate()


# =========================================
# Enrollment: post_save
# - Registra movimientos ENROLL/END si aplica
# - Recalcula contador activo por curso
# =========================================
@receiver(post_save, sender=Enrollment)
def enrollment_post_save(sender, instance: Enrollment, created: bool, **kwargs):
    # Movimiento ENROLL al crear
    if created:
        EnrollmentMovement.objects.create(
            enrollment=instance,
            movement_type="ENROLL",
            happened_at=instance.start_date,
            from_course=None,
            to_course=instance.course,
            actor=None,
            notes="Auto: creación de matrícula",
        )
    else:
        # Detecta transición a fin de matrícula
        was_active = getattr(instance, "_was_active", None)
        prev_end = getattr(instance, "_prev_end_date", None)

        ended_now = (was_active is True and instance.is_active is False) or (
            prev_end is None and instance.end_date is not None
        )
        if ended_now:
            # Evita duplicados
            exists = EnrollmentMovement.objects.filter(
                enrollment=instance,
                movement_type="END",
                happened_at=instance.end_date,
            ).exists()
            if not exists:
                EnrollmentMovement.objects.create(
                    enrollment=instance,
                    movement_type="END",
                    happened_at=instance.end_date or localdate(),
                    from_course=instance.course,
                    to_course=None,
                    actor=None,
                    notes="Auto: término de matrícula",
                )

    # Recalcular contadores del curso afectado y del curso previo
    _update_course_active_count(instance.course_id)
    prev_course_id = getattr(instance, "_prev_course_id", None)
    if prev_course_id and prev_course_id != instance.course_id:
        _update_course_active_count(prev_course_id)


# =========================================
# Enrollment: post_delete
# - Recalcula contador del curso
# =========================================
@receiver(post_delete, sender=Enrollment)
def enrollment_post_delete(sender, instance: Enrollment, **kwargs):
    _update_course_active_count(instance.course_id)
