"""Audited CSV and Excel (.xlsx) export service preventing silent data exfiltration."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from core.events import EventBus
from core.exceptions import PermissionDenied
from core.permissions import Perm
from db.engine import ConnectionFactory
from db.transaction import transaction
from models.user import User
from security.export_guard import authorize_export
from services.audit_service import AuditService
from utils.csv_io import write_csv_dicts
from utils.excel_io import write_xlsx_dicts


class ExportService:
    """Exports tabular reports to CSV/XLSX while recording every export in audit_log."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._audit = AuditService(db_factory, bus)

    def _export(
        self,
        actor: User | None,
        *,
        fmt: str,
        report_key: str,
        columns: Sequence[str],
        rows: Sequence[dict[str, Any]],
        output_path: Path,
        filters: dict[str, Any] | None = None,
    ) -> Path:
        try:
            authed, watermark = authorize_export(actor)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=Perm.DATA_EXPORT, entity_type="export", entity_id=report_key
            )
            raise

        cols = list(columns)
        projected = [{c: row.get(c, "") for c in cols} for row in rows]
        if fmt == "csv":
            out = write_csv_dicts(output_path, cols, projected)
        else:
            out = write_xlsx_dicts(output_path, cols, projected)

        with transaction(self._db_factory, self._bus) as tx:
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="DATA_EXPORTED",
                entity_type="export",
                entity_id=report_key,
                after={
                    "format": fmt,
                    "row_count": len(projected),
                    "columns": cols,
                    "filters": filters or {},
                    "watermark": watermark,
                    "output_file": out.name,
                },
            )
        return out

    def export_csv(
        self,
        actor: User | None,
        *,
        report_key: str,
        columns: Sequence[str],
        rows: Sequence[dict[str, Any]],
        output_path: Path,
        filters: dict[str, Any] | None = None,
    ) -> Path:
        return self._export(
            actor, fmt="csv", report_key=report_key, columns=columns, rows=rows, output_path=output_path, filters=filters
        )

    def export_xlsx(
        self,
        actor: User | None,
        *,
        report_key: str,
        columns: Sequence[str],
        rows: Sequence[dict[str, Any]],
        output_path: Path,
        filters: dict[str, Any] | None = None,
    ) -> Path:
        return self._export(
            actor, fmt="xlsx", report_key=report_key, columns=columns, rows=rows, output_path=output_path, filters=filters
        )
