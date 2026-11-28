"""CSV and Excel (.xlsx) bulk import service backed by stdlib csv and openpyxl."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from core.events import EventBus
from core.exceptions import ValidationError
from core.result import ImportReport
from db.engine import ConnectionFactory
from models.user import User
from security.key_manager import KeyManager
from services.student_service import StudentService
from utils.csv_io import read_csv_dicts
from utils.excel_io import read_xlsx_dicts

ProgressCallback = Callable[[int, str], None]


class ImportService:
    """Reads CSV or XLSX files and delegates validated batch insertion to StudentService."""

    def __init__(
        self,
        db_factory: ConnectionFactory,
        *,
        files_dir: Path,
        bus: EventBus | None = None,
        key_manager: KeyManager | None = None,
    ) -> None:
        self._students = StudentService(
            db_factory, files_dir=files_dir, bus=bus, key_manager=key_manager
        )

    def import_students_file(
        self,
        actor: User | None,
        file_path: Path,
        *,
        on_progress: ProgressCallback | None = None,
    ) -> ImportReport:
        """Import students from a .csv or .xlsx file with progress reporting."""
        target = Path(file_path)
        if not target.exists():
            raise ValidationError(f"File not found: {target}")

        suffix = target.suffix.lower()
        if on_progress:
            on_progress(2, f"Reading {target.name}...")

        if suffix == ".csv":
            rows = read_csv_dicts(target)
        elif suffix == ".xlsx":
            rows = read_xlsx_dicts(target)
        else:
            raise ValidationError("Unsupported file format. Please select a .csv or .xlsx file.")

        return self._students.bulk_create(actor, rows, on_progress=on_progress)
