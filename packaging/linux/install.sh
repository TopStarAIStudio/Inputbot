#!/usr/bin/env sh
# Install a built InputBot for the current user (no sudo needed):
#   ~/.local/opt/InputBot     the app
#   ~/.local/bin/InputBot     launcher on your PATH
#   app menu entry + icon
# Run it from the folder that contains the build (InputBot or InputBot/, InputBot.png, inputbot.desktop).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
OPT="$HOME/.local/opt/InputBot"
BIN="$HOME/.local/bin"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"

mkdir -p "$OPT" "$BIN" "$APPS" "$ICONS"
if [ -d "$HERE/InputBot" ]; then            # folder build: dist/InputBot/InputBot
    rm -rf "$OPT"; cp -r "$HERE/InputBot" "$OPT"
    TARGET="$OPT/InputBot"
else                                         # single-file build: dist/InputBot
    cp "$HERE/InputBot" "$OPT/InputBot"
    TARGET="$OPT/InputBot"
fi
chmod +x "$TARGET"
ln -sf "$TARGET" "$BIN/InputBot"
cp "$HERE/InputBot.png" "$ICONS/inputbot.png"
sed "s|^Exec=.*|Exec=$TARGET|" "$HERE/inputbot.desktop" > "$APPS/inputbot.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" >/dev/null 2>&1 || true

echo "InputBot installed. Start it from the app menu or run: InputBot"
if ! ldconfig -p 2>/dev/null | grep -q libxcb-cursor.so.0; then
    echo "Note: Qt needs libxcb-cursor0. Install it with:  sudo apt install libxcb-cursor0"
fi
if [ "${XDG_SESSION_TYPE:-}" = "wayland" ]; then
    echo "Note: you're on Wayland. For full support choose 'Ubuntu on Xorg' on the login screen."
fi
