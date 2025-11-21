from __future__ import annotations

import logging
from datetime import timedelta
from typing import Iterable

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from celery import shared_task

from ..models.domain import Observation, ObservationTag

logger = logging.getLogger(__name__)
User = get_user_model()


# ======================================================
# Reglas (minimalistas, extensibles)
# ======================================================
KEYWORDS_AUSENTISMO = ("ausent", "inasisten", "atras", "tarde", "retras")
KEYWORDS_CONVIVENCIA = ("convivenc", "agresi", "conflict", "respeto", "conducta")
KEYWORDS_SALUD = ("salud", "enfer", "medic", "psicol", "ansie", "estrés")

ROUTING_GROUP_BY_TYPE = {
    "ASISTENCIA": "Inspectoría",
    "CONVIVENCIA": "Convivencia Escolar",
    "SALUD": "Salud Estudiantil",
    "ACADEMICA": "Orientación Académica",
}

TAG_MAP = {
    "AUSENTISMO": ("ausentismo", "AUSENTISMO"),
    "CONVIVENCIA": ("convivencia", "CONVIVENCIA"),
    "SALUD": ("salud", "SALUD"),
    "ACADEMICA": ("academica", "ACADEMICA"),
}


# ======================================================
# Helpers
# ======================================================
def _now():
    return timezone.now()


def _ensure_tag(slug: str, name: str) -> ObservationTag:
    tag, _ = ObservationTag.objects.get_or_create(slug=slug, defaults={"name": name, "active": True})
    if not tag.active:
        tag.active = True
        tag.save(update_fields=["active"])
    return tag


def _text_matches_any(text: str, patterns: Iterable[str]) -> bool:
    t = (text or "").lower()
    return any(pat in t for pat in patterns)


def _assign_first_user_in_group(group_name: str) -> User | None:
    try:
        g = Group.objects.get(name=group_name)
    except Group.DoesNotExist:
        return None
    user = (
        User.objects.filter(groups=g, is_active=True)
        .order_by("-is_staff", "id")
        .first()
    )
    return user


def _auto_tags_for(obs: Observation) -> list[ObservationTag]:
    tags: list[ObservationTag] = []

    if obs.type in TAG_MAP:
        slug, name = TAG_MAP[obs.type]
        tags.append(_ensure_tag(slug, name))

    blob = f"{obs.title} {obs.summary} {obs.details}".lower()
    if _text_matches_any(blob, KEYWORDS_AUSENTISMO):
        tags.append(_ensure_tag("ausentismo", "AUSENTISMO"))
    if _text_matches_any(blob, KEYWORDS_CONVIVENCIA):
        tags.append(_ensure_tag("convivencia", "CONVIVENCIA"))
    if _text_matches_any(blob, KEYWORDS_SALUD):
        tags.append(_ensure_tag("salud", "SALUD"))

    uniq = {t.slug: t for t in tags}
    return list(uniq.values())


def _auto_route_for(obs: Observation) -> User | None:
    if obs.assigned_to_id:
        return None

    grp = ROUTING_GROUP_BY_TYPE.get(obs.type)
    if not grp:
        return None

    user = _assign_first_user_in_group(grp)
    return user


# ======================================================
# Tareas
# ======================================================
@shared_task(name="observaciones.process.recent")
def process_recent_observations(hours: int = 6, limit: int = 1000):
    """
    Etiquetado automático y ruteo para observaciones recientes (últimas `hours` horas).
    """
    since = _now() - timedelta(hours=hours)
    qs = (
        Observation.objects.filter(created_at__gte=since)
        .only("id", "title", "summary", "type", "details", "assigned_to", "status")
        .order_by("-created_at")[:limit]
    )
    logger.info("[OBS/PROCESS] Escaneando %s observaciones desde %s…", qs.count(), since)

    updated = 0
    routed = 0
    for obs in qs:
        try:
            tags = _auto_tags_for(obs)
            if tags:
                obs.tags.add(*tags)
                updated += 1

            user = _auto_route_for(obs)
            if user:
                obs.assigned_to = user
                obs.save(update_fields=["assigned_to", "updated_at"])
                routed += 1
        except Exception as e:
            logger.exception("[OBS/PROCESS] Error procesando OBS#%s: %s", obs.id, e)
            continue

    logger.info("[OBS/PROCESS] Completado. Etiquetas=%s · Asignados=%s", updated, routed)
    return {"tagged": updated, "routed": routed}


@shared_task(name="observaciones.process.backfill")
def process_all_open(limit_batch: int = 1000):
    """
    Reprocesa todas las observaciones **abiertas** (ABIERTA/EN_GESTION) en lotes.
    Útil para backfill o cambios de reglas.
    """
    base = Observation.objects.filter(status__in=["ABIERTA", "EN_GESTION"]).order_by("id")
    total = base.count()
    logger.info("[OBS/PROCESS] Backfill abierto: total=%s", total)

    processed = 0
    tagged = 0
    routed = 0
    while processed < total:
        batch = list(base[processed : processed + limit_batch])
        processed += len(batch)
        with transaction.atomic():
            for obs in batch:
                try:
                    tags = _auto_tags_for(obs)
                    if tags:
                        obs.tags.add(*tags)
                        tagged += 1
                    user = _auto_route_for(obs)
                    if user:
                        obs.assigned_to = user
                        obs.save(update_fields=["assigned_to", "updated_at"])
                        routed += 1
                except Exception as e:
                    logger.exception("[OBS/PROCESS] Error en OBS#%s: %s", obs.id, e)
                    continue

    logger.info("[OBS/PROCESS] Backfill completado. tagged=%s routed=%s", tagged, routed)
    return {"tagged": tagged, "routed": routed}
