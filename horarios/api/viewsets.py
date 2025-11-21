from __future__ import annotations

import csv
import io
import logging

from django.http import FileResponse, HttpResponse
from django.utils.timezone import now
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, PermissionDenied, ValidationError
from rest_framework.response import Response

from ..models.domain import BlockDefinition, Room, TimetableEntry, TimetableException
from .serializers import (
    RoomReadSerializer,
    RoomWriteSerializer,
    BlockReadSerializer,
    BlockCreateSerializer,
    BlockUpdateSerializer,
    TimetableEntryReadSerializer,
    TimetableEntryCreateSerializer,
    TimetableEntryUpdateSerializer,
    ScheduleExceptionReadSerializer,
    ScheduleExceptionCreateSerializer,
)
from .filters import (
    RoomFilter,
    BlockFilter,
    TimetableEntryFilter,
    ScheduleExceptionFilter,
)
from .permissions import IsAuthenticatedOrReadOnly
from .throttles import ExportThrottle
from ..policies import is_staffish
from ..tasks.export import (
    export_by_teacher,
    export_by_room,
    export_by_course_subject,
    export_full_period,
)
from ..schemas import (
    schema_for_block_viewset,
    schema_for_room_viewset,
    schema_for_timetable_entry_viewset,
    schema_for_exception_viewset,
)

logger = logging.getLogger(__name__)


class SmartModelViewSet(viewsets.ModelViewSet):
    """Base con mapeo de serializers por acción + filtros comunes."""
    serializer_action_classes: dict[str, type] = {}
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())


# =========================================================
# Bloques
# =========================================================
@schema_for_block_viewset()
class BlockDefinitionViewSet(SmartModelViewSet):
    queryset = BlockDefinition.objects.all().order_by("start_time", "code")
    permission_classes = [IsAuthenticatedOrReadOnly]
    filterset_class = BlockFilter
    search_fields = ("code", "notes")
    ordering_fields = ("start_time", "end_time", "minutes", "code", "is_active")
    serializer_class = BlockReadSerializer
    serializer_action_classes = {
        "create": BlockCreateSerializer,
        "update": BlockUpdateSerializer,
        "partial_update": BlockUpdateSerializer,
    }


# =========================================================
# Salas
# =========================================================
@schema_for_room_viewset()
class RoomViewSet(SmartModelViewSet):
    queryset = Room.objects.all().order_by("code")
    permission_classes = [IsAuthenticatedOrReadOnly]
    filterset_class = RoomFilter
    search_fields = ("code", "name", "notes")
    ordering_fields = ("code", "name", "capacity", "is_active", "created_at")
    serializer_class = RoomReadSerializer
    serializer_action_classes = {
        "create": RoomWriteSerializer,
        "update": RoomWriteSerializer,
        "partial_update": RoomWriteSerializer,
    }

    @action(detail=True, methods=["post"], url_path="toggle")
    def toggle_active(self, request, pk=None):
        """Activa/desactiva una sala."""
        if not is_staffish(request.user):
            raise PermissionDenied("Solo personal autorizado.")
        room = self.get_object()
        room.is_active = not room.is_active
        room.save(update_fields=["is_active", "updated_at"])
        return Response({"ok": True, "is_active": room.is_active})

    @action(detail=True, methods=["get"], url_path="occupancy")
    def occupancy(self, request, pk=None):
        """
        Entradas que ocupan esta sala. Opcional: ?period=ID
        """
        room = self.get_object()
        period = request.query_params.get("period")
        qs = (
            TimetableEntry.objects.filter(room=room)
            .select_related("block", "room")
            .order_by("day_of_week", "block__start_time")
        )
        if period:
            qs = qs.filter(period_id=period)
        data = TimetableEntryReadSerializer(qs, many=True).data
        return Response({"count": len(data), "results": data})


# =========================================================
# Entradas de horario
# =========================================================
@schema_for_timetable_entry_viewset()
class TimetableEntryViewSet(SmartModelViewSet):
    queryset = (
        TimetableEntry.objects.select_related("block", "room")
        .all()
        .order_by("period_id", "day_of_week", "block__start_time")
    )
    permission_classes = [IsAuthenticatedOrReadOnly]
    filterset_class = TimetableEntryFilter
    search_fields = ("notes",)
    ordering_fields = (
        "period",
        "day_of_week",
        "block__start_time",
        "block__end_time",
        "room__code",
        "teacher",
        "course_subject",
        "created_at",
    )
    serializer_class = TimetableEntryReadSerializer
    serializer_action_classes = {
        "create": TimetableEntryCreateSerializer,
        "update": TimetableEntryUpdateSerializer,
        "partial_update": TimetableEntryUpdateSerializer,
    }

    # ---------- exportaciones ----------
    @action(
        detail=False,
        methods=["get"],
        url_path="export/teacher",
        throttle_classes=[ExportThrottle],
    )
    def export_by_teacher_action(self, request):
        teacher = request.query_params.get("teacher")
        if not teacher:
            raise ValidationError("Debe indicar ?teacher=ID")
        period = request.query_params.get("period")
        out_path = export_by_teacher(teacher_id=int(teacher), period_id=int(period) if period else None)
        return _file_response_or_path(out_path)

    @action(
        detail=False,
        methods=["get"],
        url_path="export/room",
        throttle_classes=[ExportThrottle],
    )
    def export_by_room_action(self, request):
        room = request.query_params.get("room")
        if not room:
            raise ValidationError("Debe indicar ?room=ID")
        period = request.query_params.get("period")
        out_path = export_by_room(room_id=int(room), period_id=int(period) if period else None)
        return _file_response_or_path(out_path)

    @action(
        detail=False,
        methods=["get"],
        url_path="export/course-subject",
        throttle_classes=[ExportThrottle],
    )
    def export_by_course_subject_action(self, request):
        cs = request.query_params.get("course_subject")
        if not cs:
            raise ValidationError("Debe indicar ?course_subject=ID")
        period = request.query_params.get("period")
        out_path = export_by_course_subject(
            course_subject_id=int(cs),
            period_id=int(period) if period else None,
        )
        return _file_response_or_path(out_path)

    @action(
        detail=False,
        methods=["get"],
        url_path="export/period",
        throttle_classes=[ExportThrottle],
    )
    def export_full_period_action(self, request):
        period = request.query_params.get("period")
        if not period:
            raise ValidationError("Debe indicar ?period=ID")
        out_path = export_full_period(period_id=int(period))
        return _file_response_or_path(out_path)

    # ---------- chequeo de conflictos ----------
    @action(detail=False, methods=["get"], url_path="conflicts")
    def conflicts(self, request):
        """
        Detecta conflictos simples:
          - Misma sala + mismo período + mismo bloque + mismo día.
          - Mismo docente + mismo período + mismo bloque + mismo día.
        Retorna CSV por defecto o JSON si ?format=json.
        """
        period = request.query_params.get("period")
        if not period:
            raise ValidationError("Debe indicar ?period=ID")

        qs = (
            TimetableEntry.objects.filter(period_id=period)
            .select_related("block", "room")
            .order_by("day_of_week", "block__start_time")
        )

        buckets: dict[tuple, list[TimetableEntry]] = {}
        for e in qs:
            if e.room_id:
                k = ("room", e.period_id, e.day_of_week, e.block_id, e.room_id)
                buckets.setdefault(k, []).append(e)
            if e.teacher_id:
                k2 = ("teacher", e.period_id, e.day_of_week, e.block_id, e.teacher_id)
                buckets.setdefault(k2, []).append(e)

        conflicts = []
        for key, entries in buckets.items():
            if len(entries) > 1:
                kind = key[0]
                for e in entries:
                    conflicts.append(
                        {
                            "kind": kind,
                            "period": e.period_id,
                            "day_of_week": e.day_of_week,
                            "block": e.block_id,
                            "room": e.room_id if kind == "room" else None,
                            "teacher": e.teacher_id if kind == "teacher" else None,
                            "course_subject": e.course_subject_id,
                            "entry_id": e.id,
                        }
                    )

        if request.query_params.get("format") == "json":
            return Response({"count": len(conflicts), "results": conflicts})

        buf = io.StringIO()
        w = csv.DictWriter(
            buf,
            fieldnames=[
                "kind",
                "period",
                "day_of_week",
                "block",
                "room",
                "teacher",
                "course_subject",
                "entry_id",
            ],
        )
        w.writeheader()
        for row in conflicts:
            w.writerow(row)
        data = "\ufeff" + buf.getvalue()
        resp = HttpResponse(data, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="conflicts_{period}_{now():%Y%m%d%H%M}.csv"'
        return resp


# =========================================================
# Excepciones de horario
# =========================================================
@schema_for_exception_viewset()
class TimetableExceptionViewSet(SmartModelViewSet):
    queryset = (
        TimetableException.objects.select_related("timetable", "timetable__block", "timetable__room")
        .all()
        .order_by("-date", "timetable_id")
    )
    permission_classes = [IsAuthenticatedOrReadOnly]
    filterset_class = ScheduleExceptionFilter
    search_fields = ("reason",)
    ordering_fields = ("date", "action", "created_at")
    serializer_class = ScheduleExceptionReadSerializer
    serializer_action_classes = {
        "create": ScheduleExceptionCreateSerializer,
    }
    http_method_names = ["get", "post", "delete", "head", "options"] 

    def update(self, request, *args, **kwargs):
        raise MethodNotAllowed("PUT")

    def partial_update(self, request, *args, **kwargs):
        raise MethodNotAllowed("PATCH")


# ==============================
# helpers
# ==============================
def _file_response_or_path(path: str) -> FileResponse | Response:
    """Devuelve FileResponse si el archivo existe; si no, retorna la ruta (para storage externo)."""
    try:
        return FileResponse(open(path, "rb"), as_attachment=True, filename=path.split("/")[-1])
    except Exception:
        return Response({"ok": True, "path": path})
