from __future__ import annotations

from django.db import models
from django.db.models import Q, F

TEMPLATE_FORMATS = ("JINJA_HTML", "JINJA_TXT", "DOCX", "XLSX", "PDF", "MD")
RENDER_ENGINES = ("JINJA", "DOCX_MAILMERGE", "WKHTMLTOPDF", "WEASYPRINT", "NOP")

DOC_STATUSES = ("DRAFT", "PENDING", "RENDERED", "FAILED", "ARCHIVED")
VISIBILITY_SCOPES = ("INTERNAL", "COURSE_TEAM", "GUARDIANS", "PUBLIC")

SHARE_CHANNELS = ("PORTAL", "EMAIL", "DOWNLOAD", "EXTERNAL_LINK")

# ======================================================
# Template
# ======================================================
TEMPLATE_CONSTRAINTS = [
    models.CheckConstraint(
        check=Q(format__in=TEMPLATE_FORMATS), name="ck_dtpl_format_valid"
    ),
    models.CheckConstraint(
        check=Q(engine__in=RENDER_ENGINES), name="ck_dtpl_engine_valid"
    ),
    models.CheckConstraint(
        check=Q(current_version__gte=1), name="ck_dtpl_version_ge_1"
    ),
]
TEMPLATE_INDEXES = [
    models.Index(fields=["code"], name="ix_dtpl_code"),
    models.Index(fields=["is_active"], name="ix_dtpl_active"),
    models.Index(fields=["created_at"], name="ix_dtpl_created"),
]

# ======================================================
# Document
# ======================================================
DOCUMENT_CONSTRAINTS = [
    models.CheckConstraint(
        check=Q(status__in=DOC_STATUSES), name="ck_doc_status_valid"
    ),
    models.CheckConstraint(
        check=Q(visibility_scope__in=VISIBILITY_SCOPES), name="ck_doc_scope_valid"
    ),
    models.CheckConstraint(
        check=(Q(status="RENDERED", file__isnull=False) | ~Q(status="RENDERED")),
        name="ck_doc_render_requires_file",
    ),
    models.CheckConstraint(
        check=Q(file_size__gte=0),
        name="ck_doc_file_size_nonneg",
    ),
]
DOCUMENT_INDEXES = [
    models.Index(fields=["status", "created_at"], name="ix_doc_status_created"),
    models.Index(fields=["visibility_scope"], name="ix_doc_scope"),
    models.Index(fields=["target_ct", "target_id"], name="ix_doc_target"),
    models.Index(fields=["created_by"], name="ix_doc_author"),
    models.Index(fields=["created_at"], name="ix_doc_created"),
]

# ======================================================
# DocumentVersion
# ======================================================
DOCVERSION_CONSTRAINTS = [
    models.CheckConstraint(
        check=Q(number__gte=1), name="ck_docv_number_ge_1"
    ),
    models.CheckConstraint(
        check=Q(file_size__gte=0), name="ck_docv_file_size_nonneg"
    ),
]
DOCVERSION_INDEXES = [
    models.Index(fields=["document", "-number"], name="ix_docv_doc_number"),
    models.Index(fields=["created_at"], name="ix_docv_created"),
]

# ======================================================
# ShareLog
# ======================================================
SHARELOG_CONSTRAINTS = [
    models.CheckConstraint(
        check=Q(channel__in=SHARE_CHANNELS), name="ck_dshare_channel_valid"
    ),
]
SHARELOG_INDEXES = [
    models.Index(fields=["document", "sent_at"], name="ix_dshare_doc_when"),
    models.Index(fields=["result_ok"], name="ix_dshare_ok"),
]
