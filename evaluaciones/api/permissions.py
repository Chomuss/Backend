from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

try:
    from ..policies import (
        is_staffish,
        is_teacher,
        is_guardian,
        is_teacher_of_course_subject,
    )
except Exception:
    def is_staffish(u): return bool(u and (getattr(u, "is_staff", False) or getattr(u, "is_superuser", False)))
    def is_teacher(u): return bool(u and getattr(u, "is_teacher", False))
    def is_guardian(u): return bool(u and getattr(u, "is_guardian", False))
    def is_teacher_of_course_subject(u, cs): return False


def _is_guardian_of_student(user, student) -> bool:
    try:
        guards = getattr(student, "guardians", None)
        return bool(guards and guards.filter(pk=getattr(user, "pk", None)).exists())
    except Exception:
        return False


# =======================================================
# 1) Lectura para cualquiera; escritura para staff/docente
# =======================================================
class IsReaderAnyoneWriterAdminOrTeacher(BasePermission):
    """
    - GET/HEAD/OPTIONS: permitidos para cualquiera.
    - Mutaciones: staff o docente del CourseSubject relacionado.
    """

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True


        cs = getattr(obj, "course_subject", None)
        if cs is None and hasattr(obj, "evaluation"): 
            cs = getattr(obj.evaluation, "course_subject", None)

        if is_staffish(request.user):
            return True
        return bool(is_teacher(request.user) and cs and is_teacher_of_course_subject(request.user, cs))


# =======================================================
# 2) Lectura general; escritura solo admin
# =======================================================
class IsAdminOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return bool(request.user and is_staffish(request.user))

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        return bool(request.user and is_staffish(request.user))


# =======================================================
# 3) Para notas: lectura por staff/docente o apoderado del alumno;
# =======================================================
class IsOwnerOrTeacher(BasePermission):
    """
    - Read: staff OR docente del CourseSubject OR apoderado del estudiante.
    - Write: staff OR docente del CourseSubject.
    """

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        eval_obj = getattr(obj, "evaluation", None)
        student = getattr(obj, "student", None)
        cs = getattr(eval_obj, "course_subject", None)

        if request.method in SAFE_METHODS:
            if is_staffish(request.user):
                return True
            if cs and is_teacher(request.user) and is_teacher_of_course_subject(request.user, cs):
                return True
            if student and is_guardian(request.user) and _is_guardian_of_student(request.user, student):
                return True
            return False

        if is_staffish(request.user):
            return True
        return bool(cs and is_teacher(request.user) and is_teacher_of_course_subject(request.user, cs))
