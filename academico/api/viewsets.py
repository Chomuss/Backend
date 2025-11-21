# academico/api/viewsets.py
from __future__ import annotations

import csv
from io import StringIO

from django.apps import apps
from django.db import models, transaction
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.timezone import now
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import status, viewsets, serializers, permissions
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.filters import SearchFilter, OrderingFilter
from rest_framework.response import Response

# Dominio
from ..models.domain import (
    AcademicCalendarEvent,
    AcademicPeriod,
    Course,
    CourseSubject,
    Student,
    Subject,
    TeacherAssignment,
)

# Serializers
from .serializers import (
    AcademicCalendarEventSerializer,
    AcademicPeriodSerializer,
    CourseReadSerializer,
    CourseSubjectReadSerializer,
    CourseSubjectWriteSerializer,
    CourseWriteSerializer,
    StudentSerializer,
    SubjectSerializer,
    TeacherAssignmentSerializer,
)

# Filtros
from .filters import (
    AcademicCalendarEventFilter,
    AcademicPeriodFilter,
    CourseFilter,
    CourseSubjectFilter,
    SubjectFilter,
    TeacherAssignmentFilter,
)

# Permisos (existentes en academico.api.permissions)
from .permissions import (
    AcademicReadOnlyOrTeacherEdit,
    CanManageAcademico,
)

# Throttles
from .throttles import BulkAssignThrottle, RolloverThrottle

# Schemas
from ..schemas import (
    schema_activate_period_ok,
    schema_rollover_ok,
    schema_course_roster_ok,
    schema_export_csv,
    schema_course_subject_bulk_upsert,
    schema_assign_teacher_ok,
    schema_bulk_assign_teacher_ok,
    schema_ta_end_ok,
    schema_calendar_between,
    schema_students_suggest,
)

CSV_CT = "text/csv; charset=utf-8"


# =====================================================
# Permisos locales (para evitar dependencias cruzadas)
# =====================================================
class _BaseUserPerm(permissions.BasePermission):
    """Utilidades comunes para permisos locales."""
    bypass_staff = True

    def _is_teacher(self, user) -> bool:
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "is_teacher", False):
            return True
        try:
            return user.groups.filter(name__iregex=r"^(docentes?|profesores?)$").exists()
        except Exception:
            return False

    def _is_guardian(self, user) -> bool:
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "is_guardian", False):
            return True
        try:
            return user.groups.filter(name__iregex=r"^(apoderados?)$").exists()
        except Exception:
            return False

    def _has_any_scope(self, request, scopes: set[str]) -> bool:
        auth = getattr(request, "auth", None)
        bag: set[str] = set()
        if isinstance(auth, dict):
            if isinstance(auth.get("scope"), str):
                bag.update(s.strip() for s in auth["scope"].split() if s.strip())
            for key in ("scopes", "permissions"):
                val = auth.get(key)
                if isinstance(val, (list, tuple, set)):
                    bag.update(str(s).strip() for s in val if str(s).strip())
        return bool(bag & scopes)


class IsTeacherOrAcademicStaff(_BaseUserPerm):
    """
    Lectura/uso para docentes o staff, o usuarios con scopes de gestión.
    (Se usa en roster/export CSV.)
    """
    def has_permission(self, request, view) -> bool:
        u = request.user
        if not (u and u.is_authenticated):
            return False
        if u.is_superuser or u.is_staff:
            return True
        if self._is_teacher(u):
            return True
        return self._has_any_scope(request, {"academico.manage", "academico.admin"})


class IsGuardianOrStaff(_BaseUserPerm):
    """
    Lectura permitida a apoderados (solo verán sus hijos vía get_queryset),
    docentes y staff; escritura solo staff/manage/admin.
    """
    def has_permission(self, request, view) -> bool:
        u = request.user
        if not (u and u.is_authenticated):
            return False
        if u.is_superuser or u.is_staff:
            return True
        if request.method in permissions.SAFE_METHODS:
            if self._is_guardian(u) or self._is_teacher(u):
                return True
            if self._has_any_scope(request, {"academico.view", "academico.manage", "academico.admin"}):
                return True
            return False
        return self._has_any_scope(request, {"academico.manage", "academico.admin"})


# =====================================================
# Base con multi-serializer y backends por defecto
# =====================================================
class SmartModelViewSet(viewsets.ModelViewSet):
    filter_backends = (DjangoFilterBackend, SearchFilter, OrderingFilter)
    serializer_action_classes: dict[str, type[serializers.BaseSerializer]] = {}

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())

    @staticmethod
    def _bool(q: str | None):
        if q is None:
            return None
        return q.lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


# =====================================================
# Períodos Académicos
# =====================================================
class AcademicPeriodViewSet(SmartModelViewSet):
    queryset = AcademicPeriod.objects.all().order_by("-start_date", "name")
    serializer_class = AcademicPeriodSerializer
    filterset_class = AcademicPeriodFilter
    permission_classes = [CanManageAcademico]
    search_fields = ("name",)
    ordering_fields = ("start_date", "end_date", "name", "is_active")
    ordering = ("-start_date",)

    @action(detail=False, methods=["get"], url_path="current")
    def current(self, request):
        obj = AcademicPeriod.objects.active().first()
        ser = self.get_serializer(obj)
        return Response(ser.data if obj else None)

    @schema_activate_period_ok
    @action(detail=True, methods=["post"], url_path="activate")
    @transaction.atomic
    def activate(self, request, pk=None):
        """
        Activa este período y desactiva los demás de forma segura (evita condiciones de carrera).
        """
        period = self.get_object()
        AcademicPeriod.objects.select_for_update().filter(is_active=True).update(is_active=False)
        period.is_active = True
        period.full_clean()
        period.save(update_fields=["is_active"])
        return Response({"status": "activated", "id": period.id}, status=status.HTTP_200_OK)

    @schema_rollover_ok
    @action(
        detail=True,
        methods=["post"],
        url_path="rollover",
        permission_classes=[CanManageAcademico],
        throttle_classes=[RolloverThrottle],
    )
    @transaction.atomic
    def rollover(self, request, pk=None):
        """
        Clona estructura (cursos y course-subjects, sin matrículas).
        Body:
          {
            "target_name": "2026",
            "copy_homerooms": true,
            "copy_teachers": true,
            "only_active": true
          }
        """
        source = self.get_object()
        target_name = (request.data.get("target_name") or "").strip()
        if not target_name:
            raise ValidationError("Debe enviar 'target_name'.")

        copy_homerooms = bool(request.data.get("copy_homerooms", True))
        copy_teachers = bool(request.data.get("copy_teachers", True))
        only_active = bool(request.data.get("only_active", True))

        target, _ = AcademicPeriod.objects.get_or_create(
            name=target_name,
            defaults={
                "start_date": source.start_date.replace(year=source.start_date.year + 1),
                "end_date": source.end_date.replace(year=source.end_date.year + 1),
                "is_active": False,
            },
        )

        new_courses: dict[tuple[int, str], Course] = {}
        src_courses = Course.objects.filter(period=source).only(
            "grade", "section", "alias", "capacity", "homeroom_teacher_id", "is_active"
        )
        for c in src_courses:
            dest, _ = Course.objects.get_or_create(
                period=target,
                grade=c.grade,
                section=c.section,
                defaults={
                    "alias": c.alias,
                    "capacity": c.capacity,
                    "homeroom_teacher_id": c.homeroom_teacher_id if copy_homerooms else None,
                    "is_active": True if c.is_active else False,
                },
            )
            new_courses[(c.grade, c.section)] = dest

        src_cs = (
            CourseSubject.objects.select_related("course", "subject", "teacher")
            .filter(course__period=source)
            .only("course__grade", "course__section", "subject_id", "teacher_id", "weekly_hours", "is_elective", "active")
        )
        if only_active:
            src_cs = src_cs.filter(active=True)

        bulk: list[CourseSubject] = []
        for cs in src_cs:
            dest_course = new_courses[(cs.course.grade, cs.course.section)]
            exists = CourseSubject.objects.filter(course=dest_course, subject=cs.subject).exists()
            if exists:
                continue
            bulk.append(
                CourseSubject(
                    course=dest_course,
                    subject=cs.subject,
                    teacher=cs.teacher if copy_teachers else None,
                    weekly_hours=cs.weekly_hours,
                    is_elective=cs.is_elective,
                    active=cs.active,
                )
            )
        if bulk:
            CourseSubject.objects.bulk_create(bulk, ignore_conflicts=True)

        ser = AcademicPeriodSerializer(target, context={"request": request})
        return Response({"ok": True, "target": ser.data}, status=status.HTTP_201_CREATED)


# =====================================================
# Asignaturas (Subjects)
# =====================================================
class SubjectViewSet(SmartModelViewSet):
    queryset = Subject.objects.all().order_by("name")
    serializer_class = SubjectSerializer
    filterset_class = SubjectFilter
    permission_classes = [AcademicReadOnlyOrTeacherEdit]
    search_fields = ("name", "short_name", "code")
    ordering_fields = ("name", "area", "active", "code")
    ordering = ("name",)


# =====================================================
# Cursos (Course)  — sin mutar matrículas aquí
# =====================================================
class CourseViewSet(SmartModelViewSet):
    """
    Importante: TODA la mutación de matrículas se hace en la app `matriculas`.
    Aquí solo lectura y utilidades del curso (roster/export).
    """
    queryset = Course.objects.select_related("period", "homeroom_teacher").all()
    serializer_class = CourseReadSerializer
    serializer_action_classes = {
        "create": CourseWriteSerializer,
        "update": CourseWriteSerializer,
        "partial_update": CourseWriteSerializer,
    }
    filterset_class = CourseFilter
    permission_classes = [AcademicReadOnlyOrTeacherEdit]
    search_fields = ("section", "alias", "period__name")
    ordering_fields = ("period__start_date", "grade", "section", "capacity", "is_active")
    ordering = ("period__start_date", "grade", "section")

    def perform_create(self, serializer):
        period = serializer.validated_data.get("period")
        if not period.is_active:
            raise ValidationError("No se pueden crear cursos en un período inactivo.")
        serializer.save()

    def perform_update(self, serializer):
        period = serializer.validated_data.get("period", serializer.instance.period)
        if not period.is_active:
            raise ValidationError("No se pueden modificar cursos de un período inactivo.")
        serializer.save()

    @schema_course_roster_ok
    @action(
        detail=True,
        methods=["get"],
        url_path="roster",
        permission_classes=[IsTeacherOrAcademicStaff],
    )
    def roster(self, request, pk=None):
        """Lista de estudiantes activos del curso (solo lectura)."""
        if not apps.is_installed("matriculas"):
            return Response({"detail": "La app 'matriculas' no está instalada."}, status=501)

        from matriculas.models import Enrollment  # import local para evitar ciclos

        course = self.get_object()
        enrolls = (
            Enrollment.objects.select_related("student")
            .filter(course=course, is_active=True)
            .order_by("student__last_name", "student__first_name")
        )
        data = [
            {
                "enrollment_id": e.id,
                "student_id": e.student_id,
                "student_name": e.student.full_name,
                "rut": e.student.rut,
                "start_date": e.start_date,
            }
            for e in enrolls
        ]
        return Response(data)

    @schema_export_csv
    @action(
        detail=True,
        methods=["get"],
        url_path="export-csv",
        permission_classes=[IsTeacherOrAcademicStaff],
    )
    def export_csv(self, request, pk=None):
        """Exporta CSV de matrícula activa del curso (solo lectura)."""
        if not apps.is_installed("matriculas"):
            return Response({"detail": "La app 'matriculas' no está instalada."}, status=501)

        from matriculas.models import Enrollment  # import local para evitar ciclos

        course = self.get_object()
        enrolls = (
            Enrollment.objects.select_related("student")
            .filter(course=course, is_active=True)
            .order_by("student__last_name", "student__first_name")
        )
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(
            ["enrollment_id", "student_id", "full_name", "rut", "start_date", "course", "period"]
        )
        for e in enrolls:
            w.writerow(
                [
                    e.id,
                    e.student_id,
                    e.student.full_name,
                    e.student.rut or "",
                    e.start_date.isoformat(),
                    course.label,
                    course.period.name,
                ]
            )
        resp = HttpResponse(buf.getvalue(), content_type=CSV_CT)
        resp["Content-Disposition"] = f'attachment; filename="course_{course.id}_roster.csv"'
        return resp


# =====================================================
# CourseSubject (Asignaturas por Curso)
# =====================================================
class CourseSubjectViewSet(SmartModelViewSet):
    queryset = CourseSubject.objects.select_related(
        "course", "course__period", "subject", "teacher"
    ).all()
    serializer_class = CourseSubjectReadSerializer
    serializer_action_classes = {
        "create": CourseSubjectWriteSerializer,
        "update": CourseSubjectWriteSerializer,
        "partial_update": CourseSubjectWriteSerializer,
        "bulk_upsert": CourseSubjectWriteSerializer,
    }
    filterset_class = CourseSubjectFilter
    permission_classes = [AcademicReadOnlyOrTeacherEdit]
    search_fields = ("course__section", "subject__name", "subject__code", "course__period__name")
    ordering_fields = (
        "course__period__start_date",
        "course__grade",
        "course__section",
        "subject__name",
        "weekly_hours",
        "active",
    )
    ordering = ("course__period__start_date", "course__grade", "course__section", "subject__name")

    def perform_create(self, serializer):
        course = serializer.validated_data.get("course")
        if not course.is_active:
            raise ValidationError("El curso está inactivo.")
        serializer.save()

    def perform_update(self, serializer):
        course = serializer.validated_data.get("course", serializer.instance.course)
        if not course.is_active:
            raise ValidationError("No se puede editar una asignatura de un curso inactivo.")
        serializer.save()

    @schema_course_subject_bulk_upsert
    @action(
        detail=False,
        methods=["post"],
        url_path="bulk-upsert",
        permission_classes=[CanManageAcademico],
        throttle_classes=[BulkAssignThrottle],
    )
    @transaction.atomic
    def bulk_upsert(self, request):
        """Carga o actualiza múltiples CourseSubject en lote."""
        items = request.data
        if not isinstance(items, list) or not items:
            raise ValidationError("Debe enviar una lista no vacía.")

        created_or_updated, errors = [], []
        for idx, payload in enumerate(items):
            s = CourseSubjectWriteSerializer(data=payload)
            if not s.is_valid():
                errors.append({"index": idx, "errors": s.errors})
                continue
            vd = s.validated_data
            course, subject = vd["course"], vd["subject"]
            cs, created = CourseSubject.objects.get_or_create(
                course=course,
                subject=subject,
                defaults={
                    "weekly_hours": vd.get("weekly_hours", 2),
                    "is_elective": vd.get("is_elective", False),
                    "active": vd.get("active", True),
                },
            )
            if not created:
                changed = False
                for field in ("weekly_hours", "is_elective", "active"):
                    if field in vd and getattr(cs, field) != vd[field]:
                        setattr(cs, field, vd[field])
                        changed = True
                if changed:
                    cs.full_clean()
                    cs.save()
            created_or_updated.append(cs.id)

        code = status.HTTP_207_MULTI_STATUS if errors else status.HTTP_200_OK
        return Response({"ok_ids": created_or_updated, "errors": errors}, status=code)

    @schema_assign_teacher_ok
    @action(
        detail=True,
        methods=["post"],
        url_path="assign-teacher",
        permission_classes=[CanManageAcademico],
    )
    @transaction.atomic
    def assign_teacher(self, request, pk=None):
        """Asigna un docente al CourseSubject. Body: {"teacher_id": <int>}"""
        cs = self.get_object()
        tid = request.data.get("teacher_id")
        if not tid:
            raise ValidationError("Debe indicar 'teacher_id'.")

        from django.contrib.auth import get_user_model  # import local
        User = get_user_model()

        try:
            teacher = User.objects.get(pk=int(tid))
        except Exception:
            raise ValidationError("Docente no encontrado.")

        if not teacher.is_active:
            raise ValidationError("No se puede asignar un usuario inactivo.")
        if not getattr(teacher, "is_teacher", False):
            raise ValidationError("El usuario seleccionado no es docente.")

        cs.teacher = teacher
        cs.save(update_fields=["teacher"])
        return Response({"ok": True, "course_subject_id": cs.id, "teacher_id": teacher.id})

    @schema_bulk_assign_teacher_ok
    @action(
        detail=False,
        methods=["post"],
        url_path="bulk-assign-teacher",
        permission_classes=[CanManageAcademico],
        throttle_classes=[BulkAssignThrottle],
    )
    @transaction.atomic
    def bulk_assign_teacher(self, request):
        """
        Asigna un docente a múltiples CourseSubject.
        Body: {"teacher_id": <int>, "course_subject_ids": [..]}
        """
        teacher_id = request.data.get("teacher_id")
        cs_ids = request.data.get("course_subject_ids") or []
        if not teacher_id or not isinstance(cs_ids, list) or not cs_ids:
            raise ValidationError("Debe indicar 'teacher_id' y lista 'course_subject_ids'.")

        from django.contrib.auth import get_user_model
        User = get_user_model()
        try:
            teacher = User.objects.get(pk=int(teacher_id))
        except Exception:
            raise ValidationError("Docente no encontrado.")

        if not teacher.is_active:
            raise ValidationError("No se puede asignar un usuario inactivo.")
        if not getattr(teacher, "is_teacher", False):
            raise ValidationError("El usuario seleccionado no es docente.")

        updated, errors = [], []
        for cid in cs_ids:
            try:
                cs = CourseSubject.objects.get(pk=int(cid))
                cs.teacher = teacher
                cs.save(update_fields=["teacher"])
                updated.append(cs.id)
            except Exception as exc:
                errors.append({"course_subject_id": cid, "error": str(exc)})
        code = status.HTTP_207_MULTI_STATUS if errors else status.HTTP_200_OK
        return Response({"updated_ids": updated, "errors": errors}, status=code)


# =====================================================
# Asignaciones Docentes (históricas)
# =====================================================
class TeacherAssignmentViewSet(SmartModelViewSet):
    queryset = TeacherAssignment.objects.select_related(
        "course_subject", "course_subject__course", "course_subject__subject", "teacher"
    ).all()
    serializer_class = TeacherAssignmentSerializer
    filterset_class = TeacherAssignmentFilter
    permission_classes = [AcademicReadOnlyOrTeacherEdit]
    search_fields = (
        "teacher__username",
        "teacher__first_name",
        "teacher__last_name",
        "course_subject__course__section",
        "course_subject__subject__name",
    )
    ordering_fields = ("start_date", "end_date", "role")
    ordering = ("-start_date",)

    @schema_ta_end_ok
    @action(detail=True, methods=["post"], url_path="end", permission_classes=[CanManageAcademico])
    @transaction.atomic
    def end_assignment(self, request, pk=None):
        """Termina una asignación docente. Body: {"end_date": "YYYY-MM-DD"(opcional=hoy)}"""
        ta = self.get_object()
        if ta.end_date:
            return Response({"ok": True, "id": ta.id, "end_date": ta.end_date.isoformat()}, status=200)

        end_date = request.data.get("end_date")
        if end_date:
            try:
                end_date = timezone.datetime.fromisoformat(end_date).date()
            except Exception:
                raise ValidationError("Formato de 'end_date' inválido. Use YYYY-MM-DD.")
        else:
            end_date = now().date()

        if end_date < ta.start_date:
            raise ValidationError("La fecha de término no puede ser anterior al inicio.")

        ta.end_date = end_date
        ta.save(update_fields=["end_date"])
        return Response({"ok": True, "id": ta.id, "end_date": end_date.isoformat()})


# =====================================================
# Calendario Académico
# =====================================================
class AcademicCalendarEventViewSet(SmartModelViewSet):
    queryset = AcademicCalendarEvent.objects.select_related("period").all()
    serializer_class = AcademicCalendarEventSerializer
    filterset_class = AcademicCalendarEventFilter
    permission_classes = [AcademicReadOnlyOrTeacherEdit]
    search_fields = ("title", "location", "period__name")
    ordering_fields = ("start", "end", "event_type")
    ordering = ("start",)

    @schema_calendar_between
    @action(detail=False, methods=["get"], url_path="between")
    def between(self, request):
        """Lista eventos entre start y end (ISO 8601 con zona). ?start=...&end=..."""
        start = request.query_params.get("start")
        end = request.query_params.get("end")
        if not start or not end:
            raise ValidationError("Debe indicar 'start' y 'end'.")

        start_dt = parse_datetime(start)
        end_dt = parse_datetime(end)
        if not start_dt or not end_dt:
            raise ValidationError("Formato de fecha inválido. Use ISO 8601 (con zona horaria).")
        if end_dt < start_dt:
            raise ValidationError("'end' no puede ser anterior a 'start'.")

        qs = self.get_queryset().filter(start__lt=end_dt, end__gt=start_dt).order_by("start")
        page = self.paginate_queryset(qs)
        ser = self.get_serializer(page or qs, many=True)
        return self.get_paginated_response(ser.data) if page is not None else Response(ser.data)

    @schema_export_csv
    @action(detail=False, methods=["get"], url_path="export", permission_classes=[CanManageAcademico])
    def export(self, request):
        """Exporta eventos a CSV según filtros del list/between."""
        qs = self.filter_queryset(self.get_queryset())
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "period", "title", "event_type", "start", "end", "location"])
        for e in qs:
            w.writerow(
                [
                    e.id,
                    e.period.name,
                    e.title,
                    e.event_type,
                    e.start.isoformat(),
                    e.end.isoformat(),
                    e.location or "",
                ]
            )
        resp = HttpResponse(buf.getvalue(), content_type=CSV_CT)
        resp["Content-Disposition"] = 'attachment; filename="calendar_events.csv"'
        return resp


# =====================================================
# Estudiantes
# =====================================================
class StudentViewSet(SmartModelViewSet):
    """
    Gestión de estudiantes.
    - Apoderados ven solo sus hijos.
    - Docentes, UTP, Dirección y Staff ven todos.
    - Solo Staff / UTP / Dirección pueden editar (ver permisos).
    """
    queryset = Student.objects.prefetch_related("guardians").all()
    serializer_class = StudentSerializer
    permission_classes = [IsGuardianOrStaff]
    search_fields = ("first_name", "last_name", "middle_name", "rut", "email")
    ordering_fields = ("last_name", "first_name", "is_active", "created_at")
    ordering = ("last_name", "first_name")

    def get_queryset(self):
        user = self.request.user
        qs = super().get_queryset()
        if getattr(user, "is_guardian", False):
            qs = qs.filter(guardians=user)
        return qs.distinct()

    @schema_students_suggest
    @action(detail=False, methods=["get"], url_path="suggest")
    def suggest(self, request):
        """
        Búsqueda rápida de estudiantes (autocompletado).
        ?q=<texto>&limit=10
        """
        q = (request.query_params.get("q") or "").strip()
        limit = int(request.query_params.get("limit") or 10)
        qs = self.get_queryset()
        if q:
            qs = qs.filter(
                models.Q(first_name__icontains=q)
                | models.Q(last_name__icontains=q)
                | models.Q(rut__icontains=q)
            )
        qs = qs[: max(1, min(limit, 50))]
        data = [{"id": s.id, "label": s.full_name, "rut": s.rut} for s in qs]
        return Response(data)

    @schema_export_csv
    @action(
        detail=False,
        methods=["get"],
        url_path="export-csv",
        permission_classes=[IsTeacherOrAcademicStaff],
    )
    def export_csv(self, request):
        """Exporta listado de estudiantes (según filtros activos)."""
        qs = self.filter_queryset(self.get_queryset())
        buf = StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "full_name", "rut", "email", "phone", "active"])
        for s in qs.only("id", "last_name", "first_name", "rut", "email", "phone", "is_active"):
            w.writerow([s.id, s.full_name, s.rut or "", s.email or "", s.phone or "", s.is_active])
        resp = HttpResponse(buf.getvalue(), content_type=CSV_CT)
        resp["Content-Disposition"] = 'attachment; filename="students.csv"'
        return resp
