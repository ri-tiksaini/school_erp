#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m PyInstaller --clean --noconfirm packaging/school_erp.spec
echo "Built standalone Linux bundle at dist/school_erp/school_erp"
