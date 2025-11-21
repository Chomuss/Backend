from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ..selectors import busy_intervals_for_space, free_intervals_for_space, occupancy_summary


@dataclass
class QueryResult:
    ok: bool
    data: Any = None
    detail: str = ""


def _ok(data=None) -> QueryResult:
    return QueryResult(True, data=data)


def _fail(msg: str) -> QueryResult:
    return QueryResult(False, detail=msg)


# ------------------------------
# Consultas “ricas”
# ------------------------------
def get_busy_intervals(*, space_id: int, start_at: datetime, end_at: datetime) -> QueryResult:
    return _ok(busy_intervals_for_space(space_id=space_id, start_at=start_at, end_at=end_at))


def get_free_intervals(
    *, space_id: int, start_at: datetime, end_at: datetime, min_minutes: int = 15
) -> QueryResult:
    return _ok(free_intervals_for_space(space_id=space_id, start_at=start_at, end_at=end_at, min_minutes=min_minutes))


def get_occupancy_summary(*, space_id: int, start_at: datetime, end_at: datetime) -> QueryResult:
    return occupancy_summary(space_id=space_id, start_at=start_at, end_at=end_at)
