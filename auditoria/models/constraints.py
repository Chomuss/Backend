from __future__ import annotations

from django.db import models
from django.db.models import Q

AUDIT_VERBS = (
    "CREATE", "UPDATE", "DELETE", "READ", "EXPORT", "IMPORT",
    "ASSIGN", "UNASSIGN", "LOGIN", "LOGOUT",
    "CLOSE", "REOPEN", "SHARE", "ATTACH", "DETACH",
    "BULK_UPDATE", "STATUS_CHANGE", "RECALCULATE",
)
AUDIT_OUTCOMES = ("SUCCESS", "DENIED", "ERROR")
AUDIT_SEVERITIES = ("INFO", "WARNING", "ERROR", "CRITICAL")

# -------------------------------------------------------------------
# AuditEvent: constraints & indexes
# -------------------------------------------------------------------
AUDITEVENT_CONSTRAINTS = [
    models.CheckConstraint(name="ck_aud_verb_valid", check=Q(verb__in=AUDIT_VERBS)),
    models.CheckConstraint(name="ck_aud_outcome_valid", check=Q(outcome__in=AUDIT_OUTCOMES)),
    models.CheckConstraint(name="ck_aud_severity_valid", check=Q(severity__in=AUDIT_SEVERITIES)),
]
AUDITEVENT_INDEXES = [
    models.Index(fields=["app", "verb"], name="ix_aud_app_verb"),
    models.Index(fields=["outcome", "severity"], name="ix_aud_outcome_sev"),
    models.Index(fields=["target_ct", "target_id"], name="ix_aud_target"),
    models.Index(fields=["related_ct", "related_id"], name="ix_aud_related"),
    models.Index(fields=["created_at"], name="ix_aud_created"),
]

# -------------------------------------------------------------------
# AuditChange
# -------------------------------------------------------------------
AUDITCHANGE_INDEXES = [
    models.Index(fields=["event"], name="ix_audchg_event"),
    models.Index(fields=["field"], name="ix_audchg_field"),
]

# -------------------------------------------------------------------
# AuditDailyStat
# -------------------------------------------------------------------
AUDITDAILYSTAT_CONSTRAINTS = [
    models.CheckConstraint(name="ck_audstat_verb_valid", check=Q(verb__in=AUDIT_VERBS)),
    models.CheckConstraint(name="ck_audstat_outcome_valid", check=Q(outcome__in=AUDIT_OUTCOMES)),
    models.CheckConstraint(name="ck_audstat_nonneg", check=Q(count__gte=0)),
]
AUDITDAILYSTAT_UNIQUES = (("date", "app", "verb", "outcome"),)
