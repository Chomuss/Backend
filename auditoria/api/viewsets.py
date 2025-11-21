from __future__ import annotations

import csv
from io import StringIO

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.utils.timezone import now
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from ..models.domain import AuditEvent, AuditChange, AuditDailyStat
from .filters import AuditEventFilter, AuditChangeFilter, AuditDailyStatFilter
from .permissions import IsAuditorOrStaff
from .throttles import ExportThrottle
from .serializers import (
    AuditEventReadSerializer,
    AuditEventWriteSerializer,
    AuditChangeReadSerializer,
    AuditDailyStatReadSerializer,
)


class SmartModelViewSet(viewsets.ModelViewSet):
    """
    Base con selección de serializer por acción y filtros comunes.
    """
    serializer_action_classes: dict[str, type] = {}
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]

    def get_serializer_class(self):
        return self.serializer_action_classes.get(self.action, super().get_serializer_class())


# ======================================================
# AuditEvent
# ======================================================
class AuditEventViewSet(SmartModelViewSet):
    """
    CRUD de eventos de auditoría.
    - list/retrieve: siempre
    - create: para registrar eventos manuales/sistemas externos
    - export: CSV seguro (sin campos potencialmente sensibles)
    - stats_daily: agregados por día (conteo)
    - similar: buscar eventos similares (por fingerprint)
    """
    queryset = (
        AuditEvent.objects
        .select_related("target_ct", "related_ct")
        .prefetch_related("changes")
        .all()
    )
    permission_classes = [IsAuditorOrStaff]
    serializer_class = AuditEventReadSerializer
    serializer_action_classes = {
        "create": AuditEventWriteSerializer,
        "update": AuditEventWriteSerializer,
        "partial_update": AuditEventWriteSerializer,
    }
    filterset_class = AuditEventFilter
    search_fields = ("app", "verb", "actor_username", "actor_email", "object_repr", "tags", "request_id", "ip_address")
    ordering_fields = ("occurred_at", "severity", "outcome", "app", "verb", "created_at")
    ordering = ("-occurred_at", "-id")

    # ---------- Acciones ----------
    @action(detail=False, methods=["get"], url_path="export", throttle_classes=[ExportThrottle])
    def export(self, request):
        """
        Exporta CSV seguro de eventos (sin context/changes).
        Filtros: se respetan los mismos query params del list (filterset).
        """
        qs = self.filter_queryset(self.get_queryset()).only(
            "id", "occurred_at", "app", "verb", "outcome", "severity",
            "actor_id", "actor_username", "actor_email",
            "target_ct", "target_id", "related_ct", "related_id",
            "ip_address", "user_agent", "request_id", "batch_id",
            "object_repr", "tags",
        ).order_by("-occurred_at", "-id")

        buffer = StringIO()
        w = csv.writer(buffer)
        w.writerow([
            "id", "occurred_at", "app", "verb", "outcome", "severity",
            "actor_id", "actor_username", "actor_email",
            "target_ct_id", "target_id", "related_ct_id", "related_id",
            "ip_address", "user_agent", "request_id", "batch_id",
            "object_repr", "tags",
        ])
        for ev in qs.iterator(chunk_size=2000):
            w.writerow([
                ev.id, ev.occurred_at.isoformat(), ev.app, ev.verb, ev.outcome, ev.severity,
                ev.actor_id, ev.actor_username, ev.actor_email,
                getattr(ev.target_ct, "id", None), ev.target_id,
                getattr(ev.related_ct, "id", None), ev.related_id,
                ev.ip_address, ev.user_agent, ev.request_id, ev.batch_id,
                ev.object_repr, ";".join(ev.tags or []),
            ])

        resp = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="audit_export_{now():%Y%m%d_%H%M}.csv"'
        return resp

    @action(detail=False, methods=["get"], url_path="stats-daily")
    def stats_daily(self, request):
        """
        Agrega por día el conteo de eventos del queryset filtrado.
        Params opcionales: since=YYYY-MM-DD, until=YYYY-MM-DD (inclusive).
        """
        qs = self.filter_queryset(self.get_queryset())
        since = request.query_params.get("since")
        until = request.query_params.get("until")

        if since:
            qs = qs.filter(occurred_at__date__gte=since)
        if until:
            qs = qs.filter(occurred_at__date__lte=until)

        data = (
            qs.annotate(day=TruncDate("occurred_at"))
              .values("day")
              .annotate(count=Count("id"))
              .order_by("day")
        )
        return Response(list(data))

    @action(detail=True, methods=["get"], url_path="similar")
    def similar(self, request, pk=None):
        """
        Busca eventos con el mismo fingerprint +/- 1 día del evento actual.
        """
        ev = self.get_object()
        start = ev.occurred_at.date()
        qs = (
            AuditEvent.objects
            .filter(fingerprint=ev.fingerprint, occurred_at__date__gte=start)
            .exclude(id=ev.id)
            .order_by("-occurred_at")
        )[:200]
        ser = AuditEventReadSerializer(qs, many=True)
        return Response(ser.data)


# ======================================================
# AuditChange (read-only)
# ======================================================
class AuditChangeViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AuditChange.objects.select_related("event").all()
    permission_classes = [IsAuditorOrStaff]
    serializer_class = AuditChangeReadSerializer
    filterset_class = AuditChangeFilter
    search_fields = ("field",)
    ordering_fields = ("created_at", "id")
    ordering = ("-id",)


# ======================================================
# AuditDailyStat (read-only)
# ======================================================
class AuditDailyStatViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AuditDailyStat.objects.all()
    permission_classes = [IsAuditorOrStaff]
    serializer_class = AuditDailyStatReadSerializer
    filterset_class = AuditDailyStatFilter
    search_fields = ("app", "verb", "outcome", "severity")
    ordering_fields = ("day", "count")
    ordering = ("-day",)
