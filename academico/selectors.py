from __future__ import annotations

from .services.queries import (
    PeriodKey,
    active_course_subjects_for_teacher,
    calendar_events_filter,
    course_by_natural_key,
    course_subjects_base_qs,
    course_subjects_filter,
    course_subjects_for_student,
    courses_base_qs,
    courses_filter,
    current_period,
    period_by_key,
    periods_qs,
    subject_by_code,
    subjects_base_qs,
    subjects_filter,
    teacher_assignments_base_qs,
    teacher_assignments_filter,
)

get_current_period = current_period
get_period_by_id_or_name = period_by_key
list_periods = periods_qs

course_queryset_base = courses_base_qs
get_course_by_nk = course_by_natural_key
list_courses = courses_filter

subject_queryset_base = subjects_base_qs
get_subject_by_code = subject_by_code
list_subjects = subjects_filter

course_subject_queryset_base = course_subjects_base_qs
list_course_subjects = course_subjects_filter
list_course_subjects_for_student = course_subjects_for_student

teacher_assignment_queryset_base = teacher_assignments_base_qs
list_teacher_assignments = teacher_assignments_filter
list_active_course_subjects_for_teacher = active_course_subjects_for_teacher

list_calendar_events = calendar_events_filter

__all__ = [name for name in globals().keys() if not name.startswith("_")]
