from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.db import transaction, models

from ..models.domain import (
    DocumentTemplate,
    Document,
    DocumentVersion,
    DocumentTag,
    DocumentShareLog,
)
from .validators import (
    validate_template_payload,
    validate_document_payload,
    validate_render_request,
    validate_share_payload,
)
from .renderers import render_with_template
from .storage import make_content_file

@dataclass
class CommandResult:
    ok: bool
    data: Any | None = None
    detail: str = ""

# ----------------------------------
# Helpers
# ----------------------------------
def _ok(data: Any | None = None) -> CommandResult:
    return CommandResult(True, data=data)

def _fail(msg: str) -> CommandResult:
    return CommandResult(False, detail=msg)

def _get_or_create_tags(slugs: Iterable[str]) -> list[DocumentTag]:
    """
    Crea tags faltantes y retorna la lista.
    """
    slugs = [s.strip() for s in slugs or [] if s and s.strip()]
    if not slugs:
        return []
    existing = set(DocumentTag.objects.filter(slug__in=slugs).values_list("slug", flat=True))
    missing = [s for s in slugs if s not in existing]
    if missing:
        DocumentTag.objects.bulk_create([DocumentTag(slug=s, name=s.replace("-", " ").title()) for s in missing], ignore_conflicts=True)
    return list(DocumentTag.objects.filter(slug__in=slugs))

# ----------------------------------
# Templates
# ----------------------------------
@transaction.atomic
def upsert_template(
    *,
    code: str,
    name: str,
    format: str,
    engine: str,
    file,
    description: str = "",
    default_context: Mapping[str, Any] | None = None,
    is_active: bool = True,
) -> CommandResult:
    v = validate_template_payload(code=code, format=format, engine=engine)
    if not v.ok:
        return _fail(v.detail)
    obj, created = DocumentTemplate.objects.get_or_create(code=code, defaults=dict(
        name=name, format=format, engine=engine, file=file, description=description,
        default_context=default_context or {}, is_active=is_active
    ))
    if not created:
        obj.name = name
        obj.format = format
        obj.engine = engine
        if file:
            obj.file = file
        obj.description = description
        obj.default_context = default_context or {}
        obj.is_active = is_active
        obj.full_clean()
        obj.save()
    return _ok(obj)

@transaction.atomic
def bump_template_version(*, template_id: int, actor=None, comment: str = "") -> CommandResult:
    tpl = DocumentTemplate.objects.filter(id=template_id, is_deleted=False).first()
    if not tpl:
        return _fail("Plantilla no encontrada.")
    tpl.bump_version(actor=actor, comment=comment)
    return _ok(tpl)

# ----------------------------------
# Documents
# ----------------------------------
@transaction.atomic
def create_document(
    *,
    title: str,
    template_id: int | None = None,
    target_ct_id: int | None = None,
    target_id: int | None = None,
    context: Mapping[str, Any] | None = None,
    visibility_scope: str = "INTERNAL",
    status: str = "DRAFT",
    tag_slugs: Iterable[str] = (),
    created_by=None,
) -> CommandResult:
    v = validate_document_payload(title=title, status=status, visibility_scope=visibility_scope)
    if not v.ok:
        return _fail(v.detail)

    tpl = None
    if template_id:
        tpl = DocumentTemplate.objects.filter(id=template_id, is_deleted=False).first()
        if not tpl:
            return _fail("Plantilla no encontrada.")

    ct = None
    if target_ct_id and target_id:
        ct = ContentType.objects.filter(id=target_ct_id).first()
        if not ct:
            return _fail("ContentType inválido.")

    doc = Document.objects.create(
        template=tpl,
        target_ct=ct,
        target_id=target_id if ct else None,
        title=title,
        status=status,
        visibility_scope=visibility_scope,
        context=dict(context or {}),
        created_by=created_by,
    )
    tags = _get_or_create_tags(tag_slugs)
    if tags:
        doc.tags.add(*tags)
    return _ok(doc)

@transaction.atomic
def update_document(
    *,
    document_id: int,
    patch: Mapping[str, Any],
    tag_slugs: Iterable[str] | None = None,
    watchers_ids: Iterable[int] | None = None,
) -> CommandResult:
    doc = Document.objects.filter(id=document_id, is_deleted=False).first()
    if not doc:
        return _fail("Documento no encontrado.")

    allowed = {"title", "status", "visibility_scope", "context", "template_id", "target_ct_id", "target_id", "error_message"}
    data = {k: v for k, v in (patch or {}).items() if k in allowed}

    if "visibility_scope" in data:
        dv = validate_document_payload(title=doc.title, status=data.get("status", doc.status), visibility_scope=data["visibility_scope"])
        if not dv.ok:
            return _fail(dv.detail)

    if "status" in data:
        st = validate_document_payload(title=doc.title, status=data["status"], visibility_scope=data.get("visibility_scope", doc.visibility_scope))
        if not st.ok:
            return _fail(st.detail)

    if "template_id" in data:
        tpl = DocumentTemplate.objects.filter(id=data["template_id"], is_deleted=False).first()
        if not tpl:
            return _fail("Plantilla no encontrada.")
        doc.template = tpl

    if "target_ct_id" in data:
        ct = ContentType.objects.filter(id=data["target_ct_id"]).first()
        if not ct:
            return _fail("ContentType inválido.")
        doc.target_ct = ct

    if "target_id" in data:
        doc.target_id = data["target_id"]

    for f in ("title", "status", "visibility_scope", "context", "error_message"):
        if f in data:
            setattr(doc, f, data[f])

    doc.full_clean()
    doc.save()

    if tag_slugs is not None:
        tags = _get_or_create_tags(tag_slugs)
        doc.tags.set(tags)

    if watchers_ids is not None:
        doc.watchers.set(watchers_ids)

    return _ok(doc)

@transaction.atomic
def archive_document(*, document_id: int) -> CommandResult:
    doc = Document.objects.filter(id=document_id, is_deleted=False).first()
    if not doc:
        return _fail("Documento no encontrado.")
    doc.status = "ARCHIVED"
    doc.save(update_fields=["status", "updated_at"])
    return _ok(doc)

# ----------------------------------
# Render
# ----------------------------------
@transaction.atomic
def render_document(*, document_id: int, suggested_name: str | None = None, snapshot: bool = True, actor=None) -> CommandResult:
    doc = Document.objects.select_for_update().filter(id=document_id, is_deleted=False).first()
    if not doc:
        return _fail("Documento no encontrado.")
    v = validate_render_request(template=doc.template, context=doc.context)
    if not v.ok:
        return _fail(v.detail)

    doc.mark_pending()
    rr = render_with_template(template=doc.template, context=doc.context, suggested_name=suggested_name or doc.title)
    if not rr.ok or not rr.content:
        doc.mark_failed(rr.detail or "Error al renderizar.")
        return _fail(rr.detail or "Error al renderizar.")

    cfile: ContentFile = make_content_file(rr.content, rr.filename or "documento.bin")
    doc.mark_rendered(django_file=cfile, mime=rr.mime, size=len(rr.content))

    if snapshot:
        DocumentVersion.objects.create(
            document=doc,
            number=(doc.versions.aggregate(n_max=models.Max("number")).get("n_max") or 0) + 1,
            file=doc.file,
            file_mime=doc.file_mime,
            file_size=doc.file_size,
            checksum=doc.checksum,
            created_by=actor,
            comment="Render automático",
        )

    return _ok(doc)

# ----------------------------------
# Archivos / versiones
# ----------------------------------
@transaction.atomic
def attach_file(*, document_id: int, file, mime: str | None = None, take_snapshot: bool = True, actor=None) -> CommandResult:
    doc = Document.objects.select_for_update().filter(id=document_id, is_deleted=False).first()
    if not doc:
        return _fail("Documento no encontrado.")
    size = getattr(file, "size", None)
    doc.mark_rendered(django_file=file, mime=(mime or getattr(file, "content_type", "") or ""), size=size)

    if take_snapshot:
        DocumentVersion.objects.create(
            document=doc,
            number=(doc.versions.aggregate(n_max=models.Max("number")).get("n_max") or 0) + 1,
            file=doc.file,
            file_mime=doc.file_mime,
            file_size=doc.file_size,
            checksum=doc.checksum,
            created_by=actor,
            comment="Adjunto manual",
        )
    return _ok(doc)

@transaction.atomic
def purge_versions(*, document_id: int, keep_last: int = 5) -> CommandResult:
    if keep_last < 0:
        keep_last = 0
    qs = DocumentVersion.objects.filter(document_id=document_id).order_by("-number")
    ids_keep = list(qs.values_list("id", flat=True)[:keep_last])
    removed, _ = DocumentVersion.objects.exclude(id__in=ids_keep).filter(document_id=document_id).delete()
    return _ok({"removed": removed, "kept": len(ids_keep)})

# ----------------------------------
# Tags / watchers / visibilidad
# ----------------------------------
@transaction.atomic
def add_tags(*, document_id: int, tag_slugs: Iterable[str]) -> CommandResult:
    doc = Document.objects.filter(id=document_id, is_deleted=False).first()
    if not doc:
        return _fail("Documento no encontrado.")
    tags = _get_or_create_tags(tag_slugs)
    if tags:
        doc.tags.add(*tags)
    return _ok(doc)

@transaction.atomic
def remove_tags(*, document_id: int, tag_slugs: Iterable[str]) -> CommandResult:
    doc = Document.objects.filter(id=document_id, is_deleted=False).first()
    if not doc:
        return _fail("Documento no encontrado.")
    if not tag_slugs:
        return _ok(doc)
    doc.tags.remove(*DocumentTag.objects.filter(slug__in=list(tag_slugs)))
    return _ok(doc)

@transaction.atomic
def set_visibility(*, document_id: int, scope: str) -> CommandResult:
    doc = Document.objects.filter(id=document_id, is_deleted=False).first()
    if not doc:
        return _fail("Documento no encontrado.")
    from .validators import validate_visibility
    v = validate_visibility(scope)
    if not v.ok:
        return _fail(v.detail)
    doc.visibility_scope = scope
    doc.save(update_fields=["visibility_scope", "updated_at"])
    return _ok(doc)

@transaction.atomic
def set_status(*, document_id: int, status: str) -> CommandResult:
    doc = Document.objects.filter(id=document_id, is_deleted=False).first()
    if not doc:
        return _fail("Documento no encontrado.")
    from .validators import validate_status
    v = validate_status(status)
    if not v.ok:
        return _fail(v.detail)
    doc.status = status
    doc.save(update_fields=["status", "updated_at"])
    return _ok(doc)

# ----------------------------------
# Compartición
# ----------------------------------
@transaction.atomic
def share_document(
    *,
    document_id: int,
    actor,
    channel: str,
    audience: Mapping[str, Any] | None = None,
    result_ok: bool = True,
    result_detail: str = "",
) -> CommandResult:
    doc = Document.objects.filter(id=document_id, is_deleted=False).first()
    if not doc:
        return _fail("Documento no encontrado.")
    v = validate_share_payload(channel=channel, audience=audience or {})
    if not v.ok:
        return _fail(v.detail)
    log = DocumentShareLog.objects.create(
        document=doc,
        actor=actor,
        channel=channel,
        audience=audience or {},
        result_ok=result_ok,
        result_detail=(result_detail or "")[:240],
    )
    return _ok(log)

# ----------------------------------
# Eliminación
# ----------------------------------
@transaction.atomic
def soft_delete_document(*, document_id: int) -> CommandResult:
    doc = Document.objects.filter(id=document_id, is_deleted=False).first()
    if not doc:
        return _fail("Documento no encontrado o ya eliminado.")
    doc.delete()
    return _ok(True)
