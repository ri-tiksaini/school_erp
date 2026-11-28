# School ERP v1.0 — Administrator Manual

## 1. First-Run Setup
1. Launch `python3 main.py` (or the standalone `school_erp` executable).
2. On first run, the default admin account is created (`admin` / `Admin@123456`). Change this password immediately.
3. Open **Classes & Sections** to create your active academic year (`2026-27`), classes (1–12), sections (A–D), and **Subjects**.

## 2. Role-Based Access Control (RBAC)
* **ADMIN**: Full system access (users, backups, settings, audit log).
* **PRINCIPAL**: School-wide academics, staff, fee waivers, reports, and audit log.
* **ACCOUNTANT**: Fee structures, fee collection, refunds, receipt reversals, payroll, and exports.
* **TEACHER**: Section-scoped students, daily attendance, marks entry, and report cards.
* **LIBRARIAN**: Library catalog and circulation.
* **CLERK**: Admissions, enrollments, transport, inventory, and notices.

## 3. Financial Integrity Rules
* All money is stored as exact integer paise (zero floating-point rounding drift).
* Financial receipts and finalized payslips are immutable at the SQLite trigger level—mistakes are corrected via linked negative reversal entries, never deleted.

## 4. Backups & Disaster Recovery
* Automatic encrypted backups run on exit whenever the last backup is >24 hours old.
* Weekly: open **Backup & Restore** -> **Create Encrypted Backup** -> **Copy to USB**.
* To restore: open **Backup & Restore** -> **Restore from File** -> type `RESTORE`.

## 5. Optional LAN Multi-User Mode (Phase 16)
* On the main office PC: `python3 main.py --serve-lan --host 0.0.0.0 --port 8765`
* Other school PCs connect via `server.remote_client.RemoteLanClient` using the main PC's LAN IP.
