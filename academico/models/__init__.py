# academico/models/__init__.py
from .domain import (
    AcademicCalendarEvent,
    AcademicPeriod,
    Course,
    CourseSubject,
    Student,
    Subject,
    TeacherAssignment,
)
__all__ = [
    "AcademicCalendarEvent", "AcademicPeriod", "Course", "CourseSubject",
    "Enrollment", "Student", "Subject", "TeacherAssignment",
]
