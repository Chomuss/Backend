from __future__ import annotations
import logging
from django.db.models.signals import pre_save, post_save, post_delete
from django.dispatch import receiver
from .models.domain import AcademicPeriod, Course

from ..matriculas.models.domain import Enrollment

logger = logging.getLogger(__name__)


# ======================================================
# 1) Garantizar un único período activo
# ======================================================
@receiver(pre_save, sender=AcademicPeriod)
def ensure_single_active_period(sender, instance: AcademicPeriod, **kwargs):
    if getattr(instance, "is_active", False):
        qs = AcademicPeriod.objects.filter(is_active=True)
        if instance.pk:
            qs = qs.exclude(pk=instance.pk)
        updated = qs.update(is_active=False)
        if updated:
            logger.info("signals: desactivados %s períodos al activar %s", updated, instance)


# ======================================================
# 2) Autogenerar alias de curso si viene vacío
# ======================================================
@receiver(pre_save, sender=Course)
def autofill_course_alias(sender, instance: Course, **kwargs):
    alias = (instance.alias or "").strip()
    if not alias and instance.section:
        try:
            base = instance.get_grade_display()
        except Exception:
            base = str(instance.grade)
        instance.alias = f"{base} {str(instance.section).upper()}".strip()


# ======================================================
# 3) Recalcular contadores del curso tras matrículas
# ======================================================
def _update_course_counters(course_id: int):
    from django.db.models import FieldDoesNotExist
    try:
        Course._meta.get_field("students_count")
        from .models.domain import Enrollment
        count = Enrollment.objects.filter(course_id=course_id, is_active=True).count()
        Course.objects.filter(pk=course_id).update(students_count=count)
        logger.debug("signals: actualizado students_count=%s para course_id=%s", count, course_id)
    except FieldDoesNotExist:
        return


@receiver(post_save, sender=Enrollment)
def after_enrollment_save(sender, instance: Enrollment, created, **kwargs):
    if instance.course_id:
        _update_course_counters(instance.course_id)


@receiver(post_delete, sender=Enrollment)
def after_enrollment_delete(sender, instance: Enrollment, **kwargs):
    if instance.course_id:
        _update_course_counters(instance.course_id)
