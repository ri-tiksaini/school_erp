# -*- mode: python ; coding: utf-8 -*-
# PyInstaller single-folder spec for School ERP v1.0.0 (Linux & Windows)
# Zero pandas, zero HTML/GTK/WeasyPrint DLLs.

from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

project_root = Path(SPECPATH).parent

extra_binaries = []
extra_datas = [
    (str(project_root / "db" / "migrations"), "db/migrations"),
    (str(project_root / "ui" / "styles"), "ui/styles"),
    (str(project_root / "db" / "seed" / "sample_data"), "db/seed/sample_data"),
]
local_hidden = []

for pkg in (
    "config",
    "core",
    "db",
    "models",
    "printing",
    "security",
    "server",
    "services",
    "ui",
    "utils",
    "workers",
):
    local_hidden.extend(collect_submodules(pkg))

for third_party in ("argon2", "_argon2_cffi_bindings", "cffi", "cryptography", "reportlab", "openpyxl"):
    try:
        datas, bins, hiddens = collect_all(third_party)
        extra_datas.extend(datas)
        extra_binaries.extend(bins)
        local_hidden.extend(hiddens)
    except Exception:
        pass

a = Analysis(
    [str(project_root / "main.py")],
    pathex=[str(project_root)],
    binaries=extra_binaries,
    datas=extra_datas,
    hiddenimports=[
        *local_hidden,
        "argon2",
        "_argon2_cffi_bindings",
        "keyring.backends",
        "reportlab.graphics.barcode",
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=["pandas", "numpy", "matplotlib", "tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="school_erp",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="school_erp",
)
