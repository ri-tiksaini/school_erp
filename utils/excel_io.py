"""Pure openpyxl Excel (.xlsx) reader/writer (zero pandas dependency)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook


def read_xlsx_dicts(path: Path) -> list[dict[str, str]]:
    """Stream-read the active sheet of an .xlsx workbook into normalized row dicts."""
    wb = load_workbook(filename=str(path), read_only=True, data_only=True)
    try:
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        try:
            header_row = next(rows_iter)
        except StopIteration:
            return []

        headers = [str(col or "").strip().lower() for col in header_row]
        result: list[dict[str, str]] = []
        for raw_row in rows_iter:
            if not any(cell is not None and str(cell).strip() != "" for cell in raw_row):
                continue
            item = {
                headers[idx]: ("" if idx >= len(raw_row) or raw_row[idx] is None else str(raw_row[idx]).strip())
                for idx in range(len(headers))
                if headers[idx]
            }
            result.append(item)
        return result
    finally:
        wb.close()


def write_xlsx_dicts(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> Path:
    """Write tabular rows to an .xlsx workbook using openpyxl."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.append(fieldnames)
    for row in rows:
        ws.append([row.get(col, "") for col in fieldnames])
    wb.save(str(out))
    return out
