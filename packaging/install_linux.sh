#!/usr/bin/env bash
set -euo pipefail
INSTALL_DIR="${1:-$HOME/.local/opt/school_erp}"
mkdir -p "$INSTALL_DIR" "$HOME/.local/share/applications"
cp -r dist/school_erp/* "$INSTALL_DIR/"
sed "s|/opt/school_erp|$INSTALL_DIR|g" packaging/school_erp.desktop > "$HOME/.local/share/applications/school_erp.desktop"
chmod +x "$INSTALL_DIR/school_erp"
echo "Installed School ERP to $INSTALL_DIR and registered desktop launcher."
