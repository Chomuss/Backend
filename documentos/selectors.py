from __future__ import annotations

from typing import Any, Iterable, Optional
from django.db.models import Count, Prefetch, Q

from .models.domain import (
    DocumentTemplate,
    Document,
    DocumentTag,
    DocumentVersion,
    DocumentShareLog,
)

# ------------------------------
# Templates
# ------------------------------
def list_templates(*, q: str | None = None, active_only: bool = True):
    qs = DocumentTemplate.objects.all()
    if active_only:
        qs = qs.filter(is_active=True, is_deleted=False)
    if q:
        v = q.strip()
        if v:
            qs = qs.filter(Q(code__icontains=v) | Q(name__icontains=v) | Q(description__icontains=v))
    return qs.order_by("code")

def get_template_by_code(code: str) -> DocumentTemplate | None:
    return DocumentTemplate.objects.filter(code=code, is_deleted=False).first()

# ------------------------------
# Documents
# ------------------------------
def get_document_detail(doc_id: int, *, for_user: Any | None = None) -> Document | None:
    qs = (
        Document.objects.select_related("template", "created_by", "target_ct")
        .prefetch_related(
            "tags",
            "watchers",
            Prefetch("versions", queryset=DocumentVersion.objects.order_by("-number")),
            Prefetch("share_logs", queryset=DocumentShareLog.objects.order_by("-sent_at", "-id")),
        )
    )
    if for_user and not getattr(for_user, "is_staff", False):
        qs = qs.visible_for_user(for_user)
    return qs.filter(id=doc_id, is_deleted=False).first()

def list_documents_for_user(
    *,
    user: Any,
    q: Optional[str] = None,
    status: Optional[str] = None,
    visibility: Optional[str] = None,
    tag_slugs: Iterable[str] = (),
    target_ct_id: Optional[int] = None,
    target_id: Optional[int] = None,
):
    qs = Document.objects.visible_for_user(user).select_related("template", "created_by")
    if q:
        v = q.strip()
        if v:
            qs = qs.search(v)
    if status:
        qs = qs.filter(status=status)
    if visibility:
        qs = qs.filter(visibility_scope=visibility)
    if tag_slugs:
        qs = qs.filter(tags__slug__in=list(tag_slugs))
    if target_ct_id:
        qs = qs.filter(target_ct_id=target_ct_id)
    if target_id:
        qs = qs.filter(target_id=target_id)
    return qs.distinct().order_by("-created_at", "-id")

def list_top_tags(limit: int = 20):
    return (
        DocumentTag.objects.filter(active=True)
        .annotate(usage=Count("documents"))
        .order_by("-usage", "name")[:limit]
    )

def list_versions(doc_id: int):
    return DocumentVersion.objects.filter(document_id=doc_id).order_by("-number")

def list_share_logs(doc_id: int):
    return DocumentShareLog.objects.filter(document_id=doc_id).order_by("-sent_at", "-id")
