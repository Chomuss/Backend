from __future__ import annotations

from pathlib import Path
from typing import List
from .base import Exporter, Row

class PDFExporter(Exporter):
    ext = "pdf"

    def export(self, data: List[Row], out_path: Path) -> Path:
        raise NotImplementedError("Exportador PDF no implementado (elige CSV/XLSX por ahora)")
