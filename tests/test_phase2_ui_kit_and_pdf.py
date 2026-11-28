"""Phase 2 exit tests: 5,000-row TableState sort/pagination, ReportLab PDF, and worker DB isolation."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.engine import ConnectionFactory
from db.migrator import run_migrations
from printing.builders.demo_roster_pdf import build_demo_roster_pdf
from ui.widgets.table_model import ColumnSpec, TableState
from utils.money import format_inr
from workers.task_runner import run_with_connection


def _sample_rows(count: int = 5000) -> list[dict[str, object]]:
    return [
        {
            "admission_no": f"2026-{i:04d}",
            "full_name": f"Student {i:04d}",
            "class_section": f"Class {(i % 12) + 1}-A",
            "status": "Due" if i % 2 == 0 else "Paid",
            "balance_paise": (i % 10) * 100000,
        }
        for i in range(1, count + 1)
    ]


class TestPhase2ExitCriteria(unittest.TestCase):
    """Verify 5,000-row table performance, pure-Python ReportLab output, and worker isolation."""

    def test_table_state_handles_5000_rows_sort_filter_and_paginate(self) -> None:
        columns = (
            ColumnSpec("admission_no", "Admission No"),
            ColumnSpec("full_name", "Student Name"),
            ColumnSpec("class_section", "Class"),
            ColumnSpec("status", "Status"),
            ColumnSpec(
                "balance_paise",
                "Balance",
                formatter=lambda v: format_inr(int(v)),
                sort_key=lambda r: int(r["balance_paise"]),
            ),
        )
        state = TableState(columns, page_size=50)
        rows = _sample_rows(5000)

        t0 = time.perf_counter()
        state.set_rows(rows)
        state.sort_by(4, descending=True)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertEqual(state.total_rows, 5000)
        self.assertEqual(state.total_pages, 100)
        self.assertLess(elapsed_ms, 500.0)

        page1 = state.page_rows()
        self.assertEqual(len(page1), 50)
        self.assertEqual(page1[0]["balance_paise"], 900000)

        state.set_page(100)
        page100 = state.page_rows()
        self.assertEqual(len(page100), 50)
        self.assertEqual(page100[-1]["balance_paise"], 0)

        state.set_filter("2026-4999")
        self.assertEqual(state.total_rows, 1)
        self.assertEqual(state.page_rows()[0]["admission_no"], "2026-4999")

    def test_reportlab_demo_roster_pdf_generation(self) -> None:
        rows = _sample_rows(120)
        progress_events: list[int] = []

        with tempfile.TemporaryDirectory() as tmp:
            out_pdf = Path(tmp) / "demo_roster.pdf"
            result = build_demo_roster_pdf(
                out_pdf,
                school_name="Sunrise Public School",
                rows=rows,
                generated_by="admin",
                on_progress=lambda pct, _msg: progress_events.append(pct),
            )
            self.assertTrue(result.exists())
            raw = result.read_bytes()
            self.assertTrue(raw.startswith(b"%PDF-"))
            self.assertGreater(len(raw), 2000)
            self.assertIn(100, progress_events)

    def test_worker_helper_opens_isolated_connections_across_threads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_factory = ConnectionFactory(Path(tmp) / "worker_test.db")
            applied = run_migrations(db_factory)
            expected = len(applied)

            def _read_count(conn: object) -> int:
                return int(conn.execute("SELECT COUNT(*) FROM schema_migrations;").fetchone()[0])  # type: ignore[attr-defined]

            with ThreadPoolExecutor(max_workers=6) as pool:
                futures = [
                    pool.submit(run_with_connection, db_factory, _read_count)
                    for _ in range(12)
                ]
                results = [f.result() for f in futures]

            self.assertEqual(results, [expected] * 12)


if __name__ == "__main__":
    unittest.main()
