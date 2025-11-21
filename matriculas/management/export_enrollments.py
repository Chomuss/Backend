from __future__ import annotations

import csv
import os
from datetime import datetime
from typing import Tuple

from ..models.domain import Enrollment


def export_enrollments_to_csv(
    *,
    out_dir: str,
    file_prefix: str = "enrollments",
    period_id: int | None = None,
    course_id: int | None = None,
    active: bool | None = None,
) -> Tuple[str, int]:
    """
    Genera un CSV con matrículas filtradas.
    Retorna (csv_path, count).
    """
    os.makedirs(out_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = os.path.join(out_dir, f"{file_prefix}_{ts}.csv")

    qs = Enrollment.objects.select_related("student", "course", "course__period")
    if period_id is not None:
        qs = qs.filter(course__period_id=period_id)
    if course_id is not None:
        qs = qs.filter(course_id=course_id)
    if active is not None:
        qs = qs.filter(is_active=active)

    count = 0
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "id",
                "student_id",
                "student_full_name",
                "student_rut",
                "course_id",
                "course_label",
                "period",
                "start_date",
                "end_date",
                "is_active",
            ]
        )
        for e in qs.iterator():
            w.writerow(
                [
                    e.id,
                    e.student_id,
                    getattr(e.student, "full_name", str(e.student)),
                    getattr(e.student, "rut", "") or "",
                    e.course_id,
                    getattr(e.course, "label", str(e.course)),
                    e.course.period.name if e.course_id else "",
                    e.start_date.isoformat() if e.start_date else "",
                    e.end_date.isoformat() if e.end_date else "",
                    "yes" if e.is_active else "no",
                ]
            )
            count += 1

    return path, count
