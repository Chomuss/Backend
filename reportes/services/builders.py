from __future__ import annotations

from typing import Dict, Any, List
from django.db import connection

from ..models.domain import ReportDefinition
from ..models.choices import ReportKind

Row = Dict[str, Any]

def execute_definition(definition: ReportDefinition, params: dict | None = None) -> List[Row]:
    """Construye dataset segun kind. Retorna lista de dicts."""
    params = params or {}
    if definition.kind == ReportKind.SQL:
        return _execute_sql(definition.query_sql, params=params)
    elif definition.kind == ReportKind.ORM:
        raise NotImplementedError("Builder ORM no implementado aún")
    elif definition.kind == ReportKind.CUSTOM:
        raise NotImplementedError("Builder CUSTOM no implementado aún")
    else:
        raise ValueError(f"Kind no soportado: {definition.kind}")

def _execute_sql(sql: str, params: dict) -> List[Row]:
    if not sql or not sql.strip():
        return []
    with connection.cursor() as cur:
        cur.execute(sql, params)
        cols = [c[0] for c in cur.description] if cur.description else []
        rows = cur.fetchall()
    return [{cols[i]: r[i] for i in range(len(cols))} for r in rows]
