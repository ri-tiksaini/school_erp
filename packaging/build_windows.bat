@echo off
cd /d "%~dp0\.."
python -m PyInstaller --clean --noconfirm packaging\school_erp.spec
echo Built standalone Windows bundle at dist\school_erp\school_erp.exe
