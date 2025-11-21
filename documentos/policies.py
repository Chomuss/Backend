from __future__ import annotations
from typing import Any

def is_staffish(user: Any) -> bool:
    return bool(getattr(user, "is_staff", False) or getattr(user, "is_superuser", False))

# --- Documentos ---
def can_view_document(user: Any, doc) -> bool:
    if is_staffish(user):
        return True
    uid = getattr(user, "id", None)
    return uid and (doc.author_id == uid or (doc.folder_id and getattr(doc.folder, "owner_id", None) == uid))

def can_edit_document(user: Any, doc) -> bool:
    if is_staffish(user):
        return True
    uid = getattr(user, "id", None)
    return uid and doc.author_id == uid

# --- Plantillas ---
def can_manage_templates(user: Any) -> bool:
    return is_staffish(user)

# --- Activos/Storage (seguro por defecto) ---
def can_upload_asset(user: Any) -> bool:
    return bool(getattr(user, "is_authenticated", False))

def can_view_asset(user: Any, asset) -> bool:
    return bool(getattr(user, "is_authenticated", False))
