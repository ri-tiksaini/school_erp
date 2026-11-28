"""Standard-library CSV reader/writer (zero pandas dependency)."""

from __future__ import annotations

import csv
from pathlib import Path


def read_csv_dicts(path: Path) -> list[dict[str, str]]:
    """Read a UTF-8 (with optional BOM) CSV file into a list of stripped row dicts."""
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return [
            {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            for row in reader
        ]


def write_csv_dicts(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> Path:
    """Write rows to a UTF-8 CSV file cleanly."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return out
