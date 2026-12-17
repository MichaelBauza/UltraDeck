#!/bin/bash
# Removes UltraMax and puts every setting it changed back to stock.
set -uo pipefail

DEST="$HOME/homebrew/plugins/UltraMax"
SETTINGS="$HOME/homebrew/settings/UltraMax"

if [ -f "$DEST/py_modules/ultramax/tuning.py" ]; then
  echo "Reverting tweaks..."
  sudo ULTRAMAX_STATE="$SETTINGS/state.json" python3 "$DEST/py_modules/ultramax/tuning.py" revert || true
fi

sudo systemctl stop ultramax-guardian 2>/dev/null || true
echo "Removing plugin files..."
sudo rm -rf "$DEST" "$SETTINGS" "$HOME/homebrew/logs/UltraMax" "$HOME/homebrew/data/UltraMax"
rm -f "$HOME/Desktop/UltraMax Logs.desktop"
sudo systemctl restart plugin_loader
echo "UltraMax removed. A reboot also guarantees everything is at stock."
