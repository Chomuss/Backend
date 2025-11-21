from __future__ import annotations

import csv
from pathlib import Path
from typing import List

from .base import Exporter, Row

class CSVExporter(Exporter):
    ext = "csv"

    def export(self, data: List[Row], out_path: Path) -> Path:
        headers = list(data[0].keys()) if data else []
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if headers:
                w.writerow(headers)
                for row in data:
                    w.writerow([row.get(h, "") for h in headers])
        return out_path
