from __future__ import annotations

from django.db import models


# =========================================================
# QuerySets / Managers para Evaluation
# =========================================================
class EvaluationQS(models.QuerySet):
    def published(self):
        return self.filter(is_published=True)

    def locked(self):
        return self.filter(is_locked=True)

    def open(self):
        return self.filter(is_locked=False)

    def in_period(self, period):
        """
        period: instancia o ID
        """
        pid = getattr(period, "id", period)
        return self.filter(period_id=pid)

    def for_course_subject(self, course_subject):
        """
        course_subject: instancia o ID
        """
        csid = getattr(course_subject, "id", course_subject)
        return self.filter(course_subject_id=csid)


class EvaluationManager(models.Manager):
    def get_queryset(self):
        return EvaluationQS(self.model, using=self._db)

    def published(self):
        return self.get_queryset().published()

    def open(self):
        return self.get_queryset().open()

    def in_period(self, period):
        return self.get_queryset().in_period(period)

    def for_course_subject(self, course_subject):
        return self.get_queryset().for_course_subject(course_subject)


# =========================================================
# QuerySets / Managers para EvaluationGrade
# =========================================================
class EvaluationGradeQS(models.QuerySet):
    def valid(self):
        """
        Descarta registros ANULADO (útil para promedios).
        """
        return self.exclude(status="ANU")

    def for_student(self, student):
        sid = getattr(student, "id", student)
        return self.filter(student_id=sid)

    def for_evaluation(self, evaluation):
        eid = getattr(evaluation, "id", evaluation)
        return self.filter(evaluation_id=eid)


class EvaluationGradeManager(models.Manager):
    def get_queryset(self):
        return EvaluationGradeQS(self.model, using=self._db)

    def valid(self):
        return self.get_queryset().valid()

    def for_student(self, student):
        return self.get_queryset().for_student(student)

    def for_evaluation(self, evaluation):
        return self.get_queryset().for_evaluation(evaluation)


# =========================================================
# QuerySets / Managers para PeriodClosure
# =========================================================
class PeriodClosureQS(models.QuerySet):
    def closed(self):
        return self.filter(is_closed=True)

    def open(self):
        return self.filter(is_closed=False)


class PeriodClosureManager(models.Manager):
    def get_queryset(self):
        return PeriodClosureQS(self.model, using=self._db)

    def closed(self):
        return self.get_queryset().closed()

    def open(self):
        return self.get_queryset().open()
