from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional, Sequence

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from ..models.domain import (
    AcademicCalendarEvent,
    AcademicEventType,
    AcademicPeriod,
    Course,
    CourseSubject,
    Student,
    Subject,
    TeacherAssignment,
    TeacherRole,
)

from matriculas.models.domain import Enrollment
from ..policies import (
    can_add_subject_to_course,
    can_assign_teacher,
    can_enroll,
    can_set_period_active,
    can_unenroll,
    ensure,
    event_within_period,
)
from .validators import (
    coerce_alias,
    coerce_date,
    coerce_datetime,
    coerce_grade,
    coerce_section,
    validate_capacity,
    validate_period_dates,
    validate_role,
    validate_weekly_hours,
)

UserModel = get_user_model()

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class CommandContext:
    by_user_id: Optional[int] = None
    ip: Optional[str] = None
    ua: Optional[str] = None

    @property
    def by_user(self):
        if self.by_user_id:
            try:
                return get_user_model().objects.only("id", "username").get(pk=self.by_user_id)
            except get_user_model().DoesNotExist:
                return None
        return None


# ======================================================
# Períodos académicos
# ======================================================
@transaction.atomic
def create_period(
    *,
    name: str,
    start_date,
    end_date,
    is_active: bool = False,
    ctx: CommandContext | None = None,
) -> AcademicPeriod:
    sd = coerce_date(start_date)
    ed = coerce_date(end_date)
    validate_period_dates(sd, ed)

    period = AcademicPeriod(
        name=(name or "").strip(),
        start_date=sd,
        end_date=ed,
        is_active=False,
    )
    period.full_clean()
    period.save()

    if is_active:
        set_period_active(period.id, ctx=ctx)

    logger.info(
        "academico.create_period ok id=%s active=%s by=%s",
        period.id,
        is_active,
        ctx.by_user_id if ctx else None,
    )
    return period


@transaction.atomic
def set_period_active(
    period_id: int,
    *,
    ctx: CommandContext | None = None,
) -> AcademicPeriod:
    """
    Activa un período y desactiva todos los demás (en una sola transacción).
    """
    period = AcademicPeriod.objects.select_for_update().get(pk=period_id)
    ensure(can_set_period_active(period))

    AcademicPeriod.objects.exclude(pk=period.pk).filter(is_active=True).update(is_active=False)
    period.is_active = True
    period.full_clean()
    period.save(update_fields=["is_active"])

    logger.info(
        "academico.set_period_active id=%s by=%s",
        period.id,
        ctx.by_user_id if ctx else None,
    )
    return period


# ======================================================
# Cursos
# ======================================================
@transaction.atomic
def create_course(
    *,
    period_id: int,
    grade: int,
    section: str,
    capacity: int = 45,
    alias: str | None = None,
    homeroom_teacher_id: int | None = None,
    ctx: CommandContext | None = None,
) -> Course:
    p = AcademicPeriod.objects.get(pk=period_id)
    g = coerce_grade(grade)
    s = coerce_section(section)
    cap = validate_capacity(capacity)
    alias = coerce_alias(alias)

    teacher = None
    if homeroom_teacher_id:
        teacher = UserModel.objects.get(pk=homeroom_teacher_id)

    course = Course(
        period=p,
        grade=g,
        section=s,
        capacity=cap,
        alias=alias,
        homeroom_teacher=teacher,
        is_active=True,
    )
    course.full_clean()
    try:
        course.save()
    except IntegrityError as e:
        raise ValidationError(
            "Ya existe un curso con el mismo período/nivel/sección."
        ) from e

    logger.info(
        "academico.create_course id=%s period=%s-%s section=%s by=%s",
        course.id,
        p.id,
        g,
        s,
        ctx.by_user_id if ctx else None,
    )
    return course


@transaction.atomic
def update_course(
    course_id: int,
    *,
    grade: Optional[int] = None,
    section: Optional[str] = None,
    capacity: Optional[int] = None,
    alias: Optional[str] = None,
    homeroom_teacher_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    ctx: CommandContext | None = None,
) -> Course:
    course = Course.objects.select_for_update().get(pk=course_id)

    if grade is not None:
        course.grade = coerce_grade(grade)
    if section is not None:
        course.section = coerce_section(section)
    if capacity is not None:
        course.capacity = validate_capacity(capacity)
    if alias is not None:
        course.alias = coerce_alias(alias)
    if homeroom_teacher_id is not None:
        course.homeroom_teacher = (
            UserModel.objects.get(pk=homeroom_teacher_id)
            if homeroom_teacher_id
            else None
        )
    if is_active is not None:
        course.is_active = bool(is_active)

    try:
        course.full_clean()
        course.save()
    except IntegrityError as e:
        raise ValidationError(
            "Conflicto de unicidad: período/nivel/sección ya existen."
        ) from e

    logger.info(
        "academico.update_course id=%s by=%s",
        course.id,
        ctx.by_user_id if ctx else None,
    )
    return course


@transaction.atomic
def bulk_create_courses(
    *,
    period_id: int,
    specs: Sequence[dict],
    fail_fast: bool = True,
    ctx: CommandContext | None = None,
) -> list[Course]:
    """
    Crea múltiples cursos. Cada spec puede contener:
    { grade, section, capacity?, alias?, homeroom_teacher_id? }
    """
    created: list[Course] = []
    errors: list[tuple[dict, str]] = []
    for spec in specs:
        try:
            c = create_course(
                period_id=period_id,
                grade=spec["grade"],
                section=spec["section"],
                capacity=spec.get("capacity", 45),
                alias=spec.get("alias"),
                homeroom_teacher_id=spec.get("homeroom_teacher_id"),
                ctx=ctx,
            )
            created.append(c)
        except Exception as ex:
            if fail_fast:
                raise
            errors.append((spec, str(ex)))
    if errors:
        logger.warning(
            "academico.bulk_create_courses finished with errors=%s",
            errors,
        )
    return created


# ======================================================
# Asignaturas & CourseSubject
# ======================================================
@transaction.atomic
def attach_subject_to_course(
    *,
    course_id: int,
    subject_id: int,
    weekly_hours: int = 2,
    is_elective: bool = False,
    teacher_id: int | None = None,
    ctx: CommandContext | None = None,
) -> CourseSubject:
    course = Course.objects.select_for_update().get(pk=course_id)
    subject = Subject.objects.get(pk=subject_id)
    validate_weekly_hours(weekly_hours)

    current_count = CourseSubject.objects.filter(course=course).count()
    ensure(
        can_add_subject_to_course(
            course,
            current_subjects_count=current_count,
        )
    )

    teacher = UserModel.objects.get(pk=teacher_id) if teacher_id else None

    cs = CourseSubject(
        course=course,
        subject=subject,
        weekly_hours=weekly_hours,
        is_elective=is_elective,
        teacher=teacher,
        active=True,
    )
    try:
        cs.full_clean()
        cs.save()
    except IntegrityError as e:
        raise ValidationError(
            "La asignatura ya está asociada a este curso."
        ) from e

    logger.info(
        "academico.attach_subject_to_course cs_id=%s course=%s subject=%s by=%s",
        cs.id,
        course.id,
        subject.id,
        ctx.by_user_id if ctx else None,
    )
    return cs


@transaction.atomic
def attach_subjects_bulk(
    *,
    course_id: int,
    subject_ids: Sequence[int],
    default_hours: int = 2,
    is_elective: bool = False,
    ctx: CommandContext | None = None,
) -> list[CourseSubject]:
    created: list[CourseSubject] = []
    for sid in subject_ids:
        created.append(
            attach_subject_to_course(
                course_id=course_id,
                subject_id=sid,
                weekly_hours=default_hours,
                is_elective=is_elective,
                teacher_id=None,
                ctx=ctx,
            )
        )
    return created


# ======================================================
# Matrículas
# ======================================================
@transaction.atomic
def enroll_student(
    *,
    student_id: int,
    course_id: int,
    start_date=None,
    notes: str = "",
    ctx: CommandContext | None = None,
) -> Enrollment:
    student = Student.objects.select_for_update().get(pk=student_id)
    course = Course.objects.select_for_update().get(pk=course_id)

    ensure(can_enroll(student, course))

    sd = coerce_date(start_date)
    enr = Enrollment(
        student=student,
        course=course,
        start_date=sd,
        is_active=True,
        notes=notes or "",
    )
    enr.full_clean()
    try:
        enr.save()
    except IntegrityError as e:
        raise ValidationError(
            "No se pudo crear la matrícula (conflicto de unicidad)."
        ) from e

    logger.info(
        "academico.enroll_student id=%s student=%s course=%s by=%s",
        enr.id,
        student.id,
        course.id,
        ctx.by_user_id if ctx else None,
    )
    return enr


@transaction.atomic
def unenroll(
    *,
    enrollment_id: int,
    end_date=None,
    ctx: CommandContext | None = None,
) -> Enrollment:
    enr = Enrollment.objects.select_for_update().get(pk=enrollment_id)
    ensure(can_unenroll(enr))
    ed = coerce_date(end_date) if end_date is not None else timezone.localdate()
    if ed < enr.start_date:
        raise ValidationError(
            "La fecha de término no puede ser anterior al inicio."
        )
    enr.end_date = ed
    enr.is_active = False
    enr.full_clean()
    enr.save(update_fields=["end_date", "is_active"])
    logger.info(
        "academico.unenroll id=%s by=%s",
        enr.id,
        ctx.by_user_id if ctx else None,
    )
    return enr


# ======================================================
# Asignaciones de docentes
# ======================================================
@transaction.atomic
def assign_teacher(
    *,
    course_subject_id: int,
    teacher_id: int,
    role: str = TeacherRole.TITULAR,
    start_date=None,
    end_date=None,
    ctx: CommandContext | None = None,
) -> TeacherAssignment:
    cs = CourseSubject.objects.select_for_update().get(pk=course_subject_id)
    teacher = UserModel.objects.get(pk=teacher_id)

    r = validate_role(role)
    sd = coerce_date(start_date) if start_date is not None else timezone.localdate()
    ed = coerce_date(end_date) if end_date is not None else None

    ensure(can_assign_teacher(cs, teacher, sd, ed, role=r))

    ta = TeacherAssignment(
        course_subject=cs,
        teacher=teacher,
        role=r,
        start_date=sd,
        end_date=ed,
    )
    ta.full_clean()
    try:
        ta.save()
    except IntegrityError as e:
        raise ValidationError(
            "Ya existe una asignación con la misma fecha de inicio."
        ) from e

    logger.info(
        "academico.assign_teacher id=%s cs=%s teacher=%s role=%s by=%s",
        ta.id,
        cs.id,
        teacher.id,
        r,
        ctx.by_user_id if ctx else None,
    )
    return ta


@transaction.atomic
def end_teacher_assignment(
    *,
    assignment_id: int,
    end_date=None,
    ctx: CommandContext | None = None,
) -> TeacherAssignment:
    ta = TeacherAssignment.objects.select_for_update().get(pk=assignment_id)
    ed = coerce_date(end_date) if end_date is not None else timezone.localdate()
    if ed < ta.start_date:
        raise ValidationError(
            "La fecha de término no puede ser anterior al inicio."
        )
    ta.end_date = ed
    ta.full_clean()
    ta.save(update_fields=["end_date"])
    logger.info(
        "academico.end_teacher_assignment id=%s by=%s",
        ta.id,
        ctx.by_user_id if ctx else None,
    )
    return ta


# ======================================================
# Rollover (clonado de estructura entre períodos)
# ======================================================
@dataclass(frozen=True)
class RolloverOptions:
    copy_subjects: bool = True
    copy_teachers: bool = False
    reset_active_flags: bool = True  
    default_weekly_hours: int = 2


@transaction.atomic
def rollover_period_structure(
    *,
    source_period_id: int,
    target_period_id: int,
    options: RolloverOptions | None = None,
    ctx: CommandContext | None = None,
) -> dict:
    """
    Clona cursos (y opcionalmente CourseSubject/TeacherAssignment) del período origen al destino.
    No crea estudiantes ni matrículas.
    """
    opt = options or RolloverOptions()
    src = AcademicPeriod.objects.select_for_update().get(pk=source_period_id)
    dst = AcademicPeriod.objects.select_for_update().get(pk=target_period_id)

    created_courses: dict[tuple[int, str], Course] = {}

    for c in Course.objects.filter(period=src).order_by("grade", "section"):
        new = Course(
            period=dst,
            grade=c.grade,
            section=c.section,
            alias=c.alias,
            capacity=c.capacity,
            homeroom_teacher=c.homeroom_teacher if opt.copy_teachers else None,
            is_active=True if opt.reset_active_flags else c.is_active,
        )
        try:
            new.full_clean()
            new.save()
        except IntegrityError:
            new = Course.objects.get(
                period=dst,
                grade=c.grade,
                section=c.section,
            )
        created_courses[(c.grade, c.section)] = new

        if opt.copy_subjects:
            for cs in CourseSubject.objects.filter(course=c):
                new_cs = CourseSubject(
                    course=new,
                    subject=cs.subject,
                    teacher=cs.teacher if opt.copy_teachers else None,
                    weekly_hours=cs.weekly_hours or opt.default_weekly_hours,
                    is_elective=cs.is_elective,
                    active=True if opt.reset_active_flags else cs.active,
                )
                try:
                    new_cs.full_clean()
                    new_cs.save()
                except IntegrityError:
                    new_cs = CourseSubject.objects.get(
                        course=new,
                        subject=cs.subject,
                    )

                if opt.copy_teachers:
                    for ta in cs.teacher_assignments.all():
                        start = max(dst.start_date, ta.start_date)
                        end = ta.end_date if ta.end_date else None
                        if end and end > dst.end_date:
                            end = dst.end_date
                        dec = can_assign_teacher(new_cs, ta.teacher, start, end, role=ta.role)
                        if dec.allowed:
                            TeacherAssignment.objects.create(
                                course_subject=new_cs,
                                teacher=ta.teacher,
                                role=ta.role,
                                start_date=start,
                                end_date=end,
                            )

    logger.info(
        "academico.rollover_period_structure src=%s dst=%s courses=%s by=%s",
        src.id,
        dst.id,
        len(created_courses),
        ctx.by_user_id if ctx else None,
    )
    return {
        "courses_created": len(created_courses),
    }


# ======================================================
# Calendario académico
# ======================================================
@transaction.atomic
def create_calendar_event(
    *,
    period_id: int,
    title: str,
    event_type: str = AcademicEventType.OTRO,
    start,
    end,
    location: str = "",
    notes: str = "",
    ctx: CommandContext | None = None,
) -> AcademicCalendarEvent:
    p = AcademicPeriod.objects.get(pk=period_id)
    etype = (event_type or AcademicEventType.OTRO).upper()
    if etype not in {c for c, _ in AcademicEventType.choices}:
        raise ValidationError("Tipo de evento inválido.")

    start_dt = coerce_datetime(start)
    end_dt = coerce_datetime(end)
    ensure(event_within_period(p, start_dt, end_dt))

    ev = AcademicCalendarEvent(
        period=p,
        title=(title or "").strip(),
        event_type=etype,
        start=start_dt,
        end=end_dt,
        location=(location or "").strip(),
        notes=(notes or "").strip(),
    )
    ev.full_clean()
    ev.save()

    logger.info(
        "academico.create_calendar_event id=%s period=%s by=%s",
        ev.id,
        p.id,
        ctx.by_user_id if ctx else None,
    )
    return ev


@transaction.atomic
def update_calendar_event(
    *,
    event_id: int,
    title: Optional[str] = None,
    event_type: Optional[str] = None,
    start=None,
    end=None,
    location: Optional[str] = None,
    notes: Optional[str] = None,
    ctx: CommandContext | None = None,
) -> AcademicCalendarEvent:
    ev = AcademicCalendarEvent.objects.select_for_update().select_related("period").get(
        pk=event_id
    )

    if title is not None:
        ev.title = (title or "").strip()
    if event_type is not None:
        etype = (event_type or "").upper()
        if etype not in {c for c, _ in AcademicEventType.choices}:
            raise ValidationError("Tipo de evento inválido.")
        ev.event_type = etype
    if start is not None:
        ev.start = coerce_datetime(start)
    if end is not None:
        ev.end = coerce_datetime(end)
    if (start is not None) or (end is not None):
        ensure(event_within_period(ev.period, ev.start, ev.end))
    if location is not None:
        ev.location = (location or "").strip()
    if notes is not None:
        ev.notes = (notes or "").strip()

    ev.full_clean()
    ev.save()
    logger.info(
        "academico.update_calendar_event id=%s by=%s",
        ev.id,
        ctx.by_user_id if ctx else None,
    )
    return ev


@transaction.atomic
def delete_calendar_event(
    *,
    event_id: int,
    ctx: CommandContext | None = None,
) -> None:
    ev = AcademicCalendarEvent.objects.get(pk=event_id)
    ev.delete()
    logger.info(
        "academico.delete_calendar_event id=%s by=%s",
        event_id,
        ctx.by_user_id if ctx else None,
    )


# ======================================================
# __all__
# ======================================================
__all__ = [
    "CommandContext",
    "create_period",
    "set_period_active",
    "create_course",
    "update_course",
    "bulk_create_courses",
    "attach_subject_to_course",
    "attach_subjects_bulk",
    "enroll_student",
    "unenroll",
    "assign_teacher",
    "end_teacher_assignment",
    "RolloverOptions",
    "rollover_period_structure",
    "create_calendar_event",
    "update_calendar_event",
    "delete_calendar_event",
]
