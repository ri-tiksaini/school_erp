# School ERP v1.1 — Offline-First Desktop & LAN Web Portal

Offline-first School ERP built in Python 3.11+ with PyQt6 (desktop), SQLite 3 (WAL mode), pure-Python ReportLab PDFs, and a built-in zero-install **LAN Web Portal** so any phone, tablet, or laptop on the school network can access the full ERP in a browser.

## Key Features
* **Core & Security:** SQLite WAL + `BEGIN IMMEDIATE` transactions, Argon2id password hashing, AES-256-GCM encrypted files/medical records, OS `keyring`, append-only `audit_log`, RBAC (Admin, Principal, Accountant, Teacher, Librarian, Clerk), and teacher section scoping.
* **People & Academics:** Students, guardians, staff, CSV/Excel bulk import (`openpyxl`), sub-50ms `Ctrl+K` quick lookup, academic years/classes/sections/subjects, daily attendance + day lock, exams & CBSE/GPA grading, batch PDF report cards, timetable & substitutions, and year-end promotion with 24h rollback.
* **Finance & HR:** Exact integer-paise fee structures, collection, receipts, reversal-only receipt cancellations (immutable financial ledger), Day Book, defaulters, staff leave, and monthly payroll + payslip PDFs.
* **Operations & Admin:** Library catalog & circulation, bus routes & transport, inventory & low-stock alerts, notices, academic calendar, encrypted student health/incident log, live KPI dashboard, CSV/Excel reports, encrypted `VACUUM INTO` backups, and in-app **Change Password**.
* **Multi-Device LAN Access:** Turn on **LAN Server** right inside **Settings** (or via `--serve-lan`) to serve both the **zero-install Browser Web ERP** (`http://<host-ip>:8765`) and **Desktop-to-Desktop LAN clients**.

---

## 1. Run from Source on Another PC (Linux or Windows)

### Prerequisites
* **Python 3.11+** (`python3 --version`)
* **Git** (to clone from GitHub)

### Linux / macOS
```bash
git clone <YOUR_GITHUB_REPO_URL> school_erp
cd school_erp

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# Verify everything passes (47 unit & integration tests)
python3 -m unittest discover -s tests -v

# Launch Desktop ERP
python3 main.py
```

### Windows (PowerShell)
```powershell
git clone <YOUR_GITHUB_REPO_URL> school_erp
cd school_erp

py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt

# Launch Desktop ERP
python main.py
```

### First-Run Sign In
* Default seeded administrator: **`admin`** / **`Admin@123456`**
* Click **Change Password** in the top bar immediately after signing in.
* Press **`F11`** (or click **Full Screen**) to toggle full screen, **`Ctrl+K`** for Quick Lookup, and **`F5`** to refresh.

---

## 2. Access from Any Device Without Installing Anything (LAN Web Portal)

### Step A — Start the LAN Server on the Main Office PC
* **From inside the Desktop App (no terminal needed):**
  1. Sign in as Admin and open **Settings**.
  2. Optionally check **Auto-start LAN server whenever School ERP opens**.
  3. Click **Start LAN Server** and copy the **Shareable LAN Address** (e.g. `http://192.168.1.25:8765`).
* **Or headless from terminal:**
  ```bash
  # From source:
  python3 main.py --serve-lan --host 0.0.0.0 --port 8765

  # Or from standalone bundle:
  ./dist/school_erp/school_erp --serve-lan --host 0.0.0.0 --port 8765
  ```

### Step B — Allow Port `8765` Through the Host PC's Firewall (Once)
* **Linux (UFW):** `sudo ufw allow 8765/tcp`
* **Windows (PowerShell as Admin):**
  ```powershell
  New-NetFirewallRule -DisplayName "School ERP LAN" -Direction Inbound -Protocol TCP -LocalPort 8765 -Action Allow
  ```

### Step C — Open on Any Phone, Tablet, or Laptop on the Same Wi-Fi / LAN
1. Open Chrome, Firefox, Edge, or Safari and go to **`http://<host-ip>:8765`** (find the host IP with `hostname -I` on Linux or `ipconfig` on Windows).
2. Sign in on the starting authorization screen with any School ERP account — the full ERP opens in the browser with zero downloads or installation.

*(Optional Desktop-to-Desktop LAN Mode: if another PC also has the desktop app installed, select **LAN Server (Connect via IP)** on its Sign In window and enter `http://<host-ip>:8765`.)*

---

## 3. Run Standalone Bundle on Another PC (No Python Required)

### Build the Standalone Bundle
* **Linux:**
  ```bash
  bash packaging/build_linux.sh
  # Optional: install into ~/.local/opt/school_erp with desktop menu icon
  bash packaging/install_linux.sh
  ```
* **Windows:**
  ```cmd
  packaging\build_windows.bat
  ```

### Transfer to Another PC
1. Copy the **entire** `dist/school_erp/` folder (do **not** copy only the single `school_erp` executable — `_internal/` beside it is required).
2. On the target PC (same OS & CPU architecture), double-click or run `./school_erp` (Linux) or `school_erp.exe` (Windows).
3. To carry over existing school records, either copy your `data/` folder alongside the executable or restore an encrypted `.erpbackup` file from **Backup & Restore**.

## Documentation
* Administrator Manual: `docs/ADMIN_MANUAL.md`
* Printable Teacher Quick Start PDF: `docs/TEACHER_QUICK_START.pdf`
* Printable Backup & Disaster Recovery PDF: `docs/BACKUP_RECOVERY_GUIDE.pdf`
