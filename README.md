# School ERP v1.0.0

Offline-first desktop School ERP built strictly in Python 3.11+ with hand-written PyQt6, SQLite (WAL mode), and pure-Python ReportLab PDFs—following `plan3.md` across all 17 phases.

## Included Modules (Phases 0–17)
* **Core & Security**: SQLite WAL + `BEGIN IMMEDIATE`, post-commit `EventBus`, Argon2id passwords, AES-256-GCM encrypted files/columns, OS `keyring`, append-only `audit_log`, RBAC + parameterized teacher `scope_filter`.
* **People & Lookup**: Students, guardians (auto sibling links), staff, encrypted photos, CSV/Excel bulk import (`openpyxl`, zero `pandas`), sub-50ms FTS5 `Ctrl+K` quick lookup & USB barcode scan.
* **Academics**: Academic years, classes/sections, subjects, teacher allocations, mid-year transfers, keyboard-driven attendance (`P`/`A`/`L`/`E`), exams, CBSE/GPA/Best-of-5 grading, batch ReportLab report cards, clash-checked timetable & substitutions, year-end promotion with fee carry-forward & 24h rollback, TC/Bonafide/Character PDFs.
* **Finance & HR**: Integer-paise fee structures, collection, partial allocation, credit balances, refunds, reversal-only receipt cancellations, Day Book, receipt PDFs, staff leave, immutable monthly payroll & payslip PDFs.
* **Operations & Analytics**: Library circulation & overdue fines, capacity-enforced bus routes, inventory stock tracking, notices + acknowledgements, offline message outbox, academic calendar, encrypted health records, live KPI dashboard + pure-Qt bar chart, audited CSV/Excel reports.
* **Resilience & Packaging**: Encrypted `VACUUM INTO` backups, SHA-256 USB export & verified restore, optional FastAPI/threaded LAN JSON server (`--serve-lan`), PyInstaller Linux/Windows single-folder packaging, and printable PDF manuals in `docs/`.

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run full test suite (all 44 tests across Phases 0-17)
pytest

# Launch desktop app (default first-run admin: admin / Admin@123456)
python3 main.py

# Optional multi-user LAN server
python3 main.py --serve-lan --host 0.0.0.0 --port 8765
```

## Standalone Packaging (Linux & Windows)
* Linux: `bash packaging/build_linux.sh` then `bash packaging/install_linux.sh`
* Windows: `packaging\build_windows.bat`
