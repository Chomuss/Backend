from __future__ import annotations
from pathlib import Path
from typing import List, Dict, Any

Row = Dict[str, Any]

class Exporter:
    ext: str = ""

    def export(self, data: List[Row], out_path: Path) -> Path:
        raise NotImplementedError
