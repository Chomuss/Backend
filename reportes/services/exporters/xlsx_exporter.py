from __future__ import annotations

from pathlib import Path
from typing import List, Dict, Any

from .base import Exporter, Row

class XLSXExporter(Exporter):
    ext = "xlsx"

    def export(self, data: List[Row], out_path: Path) -> Path:
        try:
            from openpyxl import Workbook
        except Exception as e:
            raise RuntimeError("Para exportar a XLSX instala 'openpyxl'") from e
        headers = list(data[0].keys()) if data else []
        out_path.parent.mkdir(parents=True, exist_ok=True)
        wb = Workbook()
        ws = wb.active
        if headers:
            ws.append(headers)
            for row in data:
                ws.append([row.get(h, "") for h in headers])
        wb.save(out_path)
        return out_path
