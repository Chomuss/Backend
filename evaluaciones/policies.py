from __future__ import annotations

from django.contrib.auth.models import Group

MGMT_GROUPS = ("utp", "direccion", "jefatura")


# =========================================================
# Roles básicos
# =========================================================
def is_staffish(u) -> bool:
    return bool(u and (getattr(u, "is_staff", False) or getattr(u, "is_superuser", False)))


def is_teacher(u) -> bool:
    return bool(u and getattr(u, "is_teacher", False))


def is_guardian(u) -> bool:
    return bool(u and getattr(u, "is_guardian", False))


def in_mgmt_group(u) -> bool:
    if not u or not u.is_authenticated:
        return False
    try:
        gs = set(Group.objects.filter(user=u).values_list("name", flat=True))
        return any(g in gs for g in MGMT_GROUPS)
    except Exception:
        return False


def is_teacher_of_course_subject(u, course_subject) -> bool:
    if not u or not u.is_authenticated:
        return False
    # A) campo directo teacher en CourseSubject
    if getattr(course_subject, "teacher_id", None) == getattr(u, "id", None):
        return True
    # B) relación vía TeacherAssignment
    try:
        from academico.models import TeacherAssignment  
        return TeacherAssignment.objects.filter(teacher=u, course_subject=course_subject).exists()
    except Exception:
        return False


# =========================================================
# Autorizaciones específicas
# =========================================================
def ensure_authenticated(u) -> None:
    if not u or not u.is_authenticated:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied("Debe autenticarse.")


def can_view_evaluation(u, evaluation) -> bool:
    if is_staffish(u) or in_mgmt_group(u):
        return True
    if is_teacher(u) and is_teacher_of_course_subject(u, evaluation.course_subject):
        return True
    # Guardians: podrían ver SOLO si está publicada
    if is_guardian(u) and evaluation.is_published:
        return True
    return False


def can_edit_evaluation(u, evaluation) -> bool:
    if is_staffish(u) or in_mgmt_group(u):
        return True
    return is_teacher(u) and is_teacher_of_course_subject(u, evaluation.course_subject)


def can_manage_grade(u, evaluation) -> bool:
    return can_edit_evaluation(u, evaluation)


def can_close_period_for_course_subject(u, course_subject) -> bool:
    return is_staffish(u) or in_mgmt_group(u)
