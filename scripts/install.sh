#!/bin/bash
# UltraMax installer for Steam Deck (run in Desktop Mode > Konsole).
# Needs: Decky Loader installed, and a sudo password set (run `passwd` once).
set -euo pipefail

REPO="${ULTRAMAX_REPO:-MichaelBauza/UltraDeck}"
BRANCH="${ULTRAMAX_BRANCH:-main}"
PLUGINS="$HOME/homebrew/plugins"
DEST="$PLUGINS/UltraMax"

if [ ! -d "$PLUGINS" ]; then
  echo "Decky Loader isn't installed. Get it from https://decky.xyz first, then re-run this."
  exit 1
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
if [ -n "${1:-}" ]; then
  # Install from a downloaded archive (e.g. GitHub's "Download ZIP"), useful for private repos.
  echo "Installing from $1..."
  case "$1" in
    *.zip) python3 -c 'import sys,zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$1" "$tmp" ;;
    *) tar -xzf "$1" -C "$tmp" ;;
  esac
else
  echo "Downloading UltraMax from github.com/$REPO ($BRANCH)..."
  if ! curl -fsSL "https://github.com/$REPO/archive/refs/heads/$BRANCH.tar.gz" | tar -xz -C "$tmp"; then
    echo "Download failed. If the repo is private, download it as ZIP in a browser and run:"
    echo "  bash install.sh ~/Downloads/UltraDeck-main.zip"
    exit 1
  fi
fi
src="$(dirname "$(find "$tmp" -maxdepth 3 -name plugin.json | head -n1)")"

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

# Desktop Mode shortcut that opens the error & crash log folder in Dolphin.
if [ -d "$HOME/Desktop" ]; then
  cat > "$HOME/Desktop/UltraMax Logs.desktop" <<DESK
[Desktop Entry]
Type=Link
Name=UltraMax Logs
Comment=UltraMax error and crash logs
Icon=folder-documents
URL=file://$HOME/homebrew/logs/UltraMax/crash
DESK
  chmod +x "$HOME/Desktop/UltraMax Logs.desktop"
fi

echo "Restarting Decky Loader..."
sudo systemctl restart plugin_loader
echo "Done. In Gaming Mode press ... (Quick Access) > Decky (plug icon) > UltraMax."
