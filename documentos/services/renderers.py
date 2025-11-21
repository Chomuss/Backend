from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional
import json

from django.template import engines as dj_engines
from django.utils.text import slugify


@dataclass
class RenderResult:
    ok: bool
    content: Optional[bytes] = None
    filename: Optional[str] = None
    mime: str = "application/octet-stream"
    detail: str = ""


def _normalize_engine(name: Optional[str]) -> str:
    """
    Acepta varios alias. Sin dependencias externas:
      - JINJA     -> DJANGO (degradación)
      - MARKDOWN  -> HTML   (sin convertir)
    """
    n = (name or "").strip().upper()
    if n in {"DJANGO", "HTML", "TEXT", "JSON"}:
        return n
    if n == "JINJA":
        return "DJANGO"
    if n == "MARKDOWN":
        return "HTML"
    return "DJANGO"


def _default_mime(engine: str) -> str:
    return {
        "DJANGO": "text/html",
        "HTML": "text/html",
        "TEXT": "text/plain",
        "JSON": "application/json",
    }.get(engine, "text/plain")


def _default_ext(mime: str) -> str:
    return {
        "text/plain": ".txt",
        "text/html": ".html",
        "application/json": ".json",
        "application/pdf": ".pdf",
    }.get(mime, ".bin")


def render_with_template(
    *,
    template: Any,
    context: Optional[dict] = None,
    suggested_name: Optional[str] = None,
) -> RenderResult:
    """
    Render mínimo sin jinja2/markdown/markdown2.
    - DJANGO: usa motor nativo de Django.
    - HTML:   devuelve el body tal cual.
    - TEXT:   devuelve el body tal cual.
    - JSON:   si body vacío -> dumps(context); si no, hace un format seguro.
    """
    try:
        ctx = dict(context or {})
        engine = _normalize_engine(getattr(template, "engine", "DJANGO"))
        body = getattr(template, "body", None)
        body = "" if body is None else str(body)

        mime = getattr(template, "output_mime", None) or _default_mime(engine)
        base_name = (
            suggested_name
            or getattr(template, "filename", None)
            or getattr(template, "name", None)
            or "documento"
        )
        base_name = slugify(str(base_name)) or "documento"
        ext = _default_ext(mime)
        filename = f"{base_name}{ext}"

        if engine == "DJANGO":
            dj = dj_engines["django"]
            tpl = dj.from_string(body)
            rendered = tpl.render(ctx)
            return RenderResult(True, content=rendered.encode("utf-8"), filename=filename, mime=mime)

        if engine == "HTML":
            return RenderResult(True, content=body.encode("utf-8"), filename=filename, mime=mime)

        if engine == "TEXT":
            return RenderResult(True, content=body.encode("utf-8"), filename=filename, mime=mime)

        if engine == "JSON":
            if not body.strip():
                rendered = json.dumps(ctx, ensure_ascii=False, indent=2)
            else:
                class _Safe(dict):
                    def __missing__(self, key):
                        return "{" + key + "}"
                rendered = body.format_map(_Safe(**ctx))
            return RenderResult(True, content=rendered.encode("utf-8"), filename=filename, mime=mime)
        
        return RenderResult(True, content=body.encode("utf-8"), filename=filename, mime="text/plain")

    except Exception as e:
        return RenderResult(False, detail=f"Error al renderizar: {e}")
