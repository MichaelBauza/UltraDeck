#!/bin/bash
# UltraMax installer for Steam Deck (run in Desktop Mode > Konsole).
# Needs: Decky Loader installed, and a sudo password set (run `passwd` once).
set -euo pipefail

REPO="${ULTRAMAX_REPO:-MichaelBauza/steamdeck-ultramax}"
BRANCH="${ULTRAMAX_BRANCH:-main}"
PLUGINS="$HOME/homebrew/plugins"
DEST="$PLUGINS/UltraMax"

if [ ! -d "$PLUGINS" ]; then
  echo "Decky Loader isn't installed. Get it from https://decky.xyz first, then re-run this."
  exit 1
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
echo "Downloading UltraMax from github.com/$REPO ($BRANCH)..."
curl -fsSL "https://github.com/$REPO/archive/refs/heads/$BRANCH.tar.gz" | tar -xz -C "$tmp"
src="$(find "$tmp" -mindepth 1 -maxdepth 1 -type d | head -n1)"

if [ ! -f "$src/dist/index.js" ]; then
  echo "Download doesn't contain a built plugin (dist/index.js missing)."
  exit 1
fi

echo "Installing to $DEST (sudo password needed)..."
sudo rm -rf "$DEST"
sudo mkdir -p "$DEST"
sudo cp -r "$src/plugin.json" "$src/package.json" "$src/main.py" "$src/py_modules" "$src/dist" "$src/LICENSE" "$src/README.md" "$DEST/"
sudo install -m 0755 "$src/scripts/uninstall.sh" "$DEST/uninstall.sh"
sudo install -m 0755 "$src/scripts/ultramax" "$DEST/ultramax"

echo "Restarting Decky Loader..."
sudo systemctl restart plugin_loader
echo "Done. In Gaming Mode press ... (Quick Access) > Decky (plug icon) > UltraMax."
