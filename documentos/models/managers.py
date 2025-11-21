from __future__ import annotations

from typing import Any

from django.db import models


DOC_STATUS_RENDERED = "RENDERED"
DOC_STATUS_PENDING = "PENDING"
DOC_STATUS_FAILED = "FAILED"
DOC_STATUS_ARCHIVED = "ARCHIVED"

SCOPE_INTERNAL = "INTERNAL"
SCOPE_COURSE_TEAM = "COURSE_TEAM"
SCOPE_GUARDIANS = "GUARDIANS"
SCOPE_PUBLIC = "PUBLIC"


# ======================================================
# Templates
# ======================================================
class DocumentTemplateQS(models.QuerySet):
    def active(self) -> "DocumentTemplateQS":
        return self.filter(is_active=True, is_deleted=False)

    def for_engine(self, engine: str) -> "DocumentTemplateQS":
        return self.filter(engine=engine)

    def search(self, q: str) -> "DocumentTemplateQS":
        q = (q or "").strip()
        if not q:
            return self
        return self.filter(models.Q(code__icontains=q) | models.Q(name__icontains=q))


class DocumentTemplateManager(models.Manager):
    def get_queryset(self) -> DocumentTemplateQS:
        return DocumentTemplateQS(self.model, using=self._db)

    def active(self) -> DocumentTemplateQS:
        return self.get_queryset().active()

    def for_engine(self, engine: str) -> DocumentTemplateQS:
        return self.get_queryset().for_engine(engine)

    def search(self, q: str) -> DocumentTemplateQS:
        return self.get_queryset().search(q)


# ======================================================
# Documentos
# ======================================================
class DocumentQS(models.QuerySet):
    def rendered(self) -> "DocumentQS":
        return self.filter(status=DOC_STATUS_RENDERED)

    def pending(self) -> "DocumentQS":
        return self.filter(status=DOC_STATUS_PENDING)

    def failed(self) -> "DocumentQS":
        return self.filter(status=DOC_STATUS_FAILED)

    def archived(self) -> "DocumentQS":
        return self.filter(status=DOC_STATUS_ARCHIVED)

    def for_target(self, ct_id: int, obj_id: int) -> "DocumentQS":
        return self.filter(target_ct_id=ct_id, target_id=obj_id)

    def visible_for_user(self, user: Any) -> "DocumentQS":
        """
        Regla segura:
          - staff ve todo
          - no staff: creados por él, watchers, visibilidad pública/curso/equipo
        """
        if not user or not getattr(user, "is_authenticated", False):
            return self.none()
        if getattr(user, "is_staff", False) or getattr(user, "is_superuser", False):
            return self
        return self.filter(
            models.Q(created_by=user)
            | models.Q(watchers=user)
            | models.Q(visibility_scope__in=(SCOPE_PUBLIC, SCOPE_COURSE_TEAM))
        ).distinct()

    def search(self, q: str) -> "DocumentQS":
        q = (q or "").strip()
        if not q:
            return self
        return self.filter(models.Q(title__icontains=q))


class DocumentManager(models.Manager):
    def get_queryset(self) -> DocumentQS:
        return DocumentQS(self.model, using=self._db)

    def rendered(self) -> DocumentQS:
        return self.get_queryset().rendered()

    def pending(self) -> DocumentQS:
        return self.get_queryset().pending()

    def failed(self) -> DocumentQS:
        return self.get_queryset().failed()

    def archived(self) -> DocumentQS:
        return self.get_queryset().archived()

    def for_target(self, ct_id: int, obj_id: int) -> DocumentQS:
        return self.get_queryset().for_target(ct_id, obj_id)

    def visible_for_user(self, user: Any) -> DocumentQS:
        return self.get_queryset().visible_for_user(user)

    def search(self, q: str) -> DocumentQS:
        return self.get_queryset().search(q)


# ======================================================
# Versiones
# ======================================================
class DocumentVersionQS(models.QuerySet):
    def latest(self) -> "DocumentVersionQS":
        return self.order_by("-number")


class DocumentVersionManager(models.Manager):
    def get_queryset(self) -> DocumentVersionQS: 
        return DocumentVersionQS(self.model, using=self._db)

    def latest(self) -> DocumentVersionQS:
        return self.get_queryset().latest()


# ======================================================
# Share logs
# ======================================================
class DocumentShareLogQS(models.QuerySet):
    def successes(self) -> "DocumentShareLogQS":
        return self.filter(result_ok=True)

    def failures(self) -> "DocumentShareLogQS":
        return self.filter(result_ok=False)

    def recent(self) -> "DocumentShareLogQS":
        return self.order_by("-sent_at")


class DocumentShareLogManager(models.Manager):
    def get_queryset(self) -> DocumentShareLogQS: 
        return DocumentShareLogQS(self.model, using=self._db)

    def successes(self) -> DocumentShareLogQS:
        return self.get_queryset().successes()

    def failures(self) -> DocumentShareLogQS:
        return self.get_queryset().failures()

    def recent(self) -> DocumentShareLogQS:
        return self.get_queryset().recent()
