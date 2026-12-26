#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Creates the F1 menu shortcuts: Eglantine, Lichii, Switch 2 Manager and
# Switch 2 Uninstall,
# each with its own bundled icon (assets/icon-*.png), and the Switch 2 Apps
# folder in EmulationStation's Switch 2 list. Run by the installer and
# after emulator updates; safe to run any time.
set -u
USERDATA="${USERDATA:-/userdata}"
DEST="$USERDATA/system/add-ons/Switch2"
APPS_USER="$USERDATA/system/.local/share/applications"
APPS_SYS="${APPS_SYS:-/usr/share/applications}"
ICONS="$DEST/assets"

desktop() {   # desktop <file> <name> <comment> <exec> <icon>
    cat > "$APPS_USER/$1" <<DESKTOP
[Desktop Entry]
Version=1.0
Type=Application
Name=$2
Comment=$3
Exec=$4
Icon=$5
Terminal=false
Categories=Game;batocera.linux;
DESKTOP
    chmod +x "$APPS_USER/$1"
}

mkdir -p "$APPS_USER"
# Icons pulled out of AppImages by earlier versions are no longer used.
rm -f "$ICONS"/icon-eglantine.svg "$ICONS"/icon-lichii.svg "$ICONS"/switch2-icon.png

desktop switch2-eglantine.desktop "Eglantine" \
    "Open Eglantine (Standard, PGO, PokeDinner or Orchid)" "$DEST/switch2-open.sh eglantine" "$ICONS/icon-eglantine.png"
desktop switch2-lichii.desktop "Lichii" \
    "Open Lichii (Standard, PGO or Fritchii)" "$DEST/switch2-open.sh lichii" "$ICONS/icon-lichii.png"
desktop switch2-manager.desktop "Switch 2 Manager" \
    "Artwork for your games, updates and settings" \
    "python3 $DEST/switch2-manager" "$ICONS/icon-manager.png"
desktop switch2-uninstall.desktop "Switch 2 Uninstall" \
    "Remove the Switch 2 add-on (keeps games, keys and saves)" \
    "$DEST/switch2-terminal.sh $DEST/Uninstall-Switch2.sh" "$ICONS/icon-switch2.png"
# Shortcuts of earlier versions: Switch 2 Setup, Switch 2 Update and Switch 2 Settings (now Switch 2 Manager).
for old in switch2-setup.desktop switch2-update.desktop switch2-settings.desktop; do
    rm -f "$APPS_USER/$old" "$APPS_SYS/$old" 2>/dev/null
done

# The Switch 2 Apps folder in EmulationStation, with its artwork.
USERDATA="$USERDATA" python3 "$DEST/switch2.py" es-apps >/dev/null 2>&1 || true

# /usr/share/applications is rebuilt every boot; the "switch2" service
# symlinks these shortcuts into it at startup. Refresh the links now too.
SERVICE="$USERDATA/system/services/switch2"
[[ -f "$SERVICE" ]] && USERDATA="$USERDATA" APPS_SYS="$APPS_SYS" LOGO_DEST="${LOGO_DEST:-}" THEME_ROOTS="${THEME_ROOTS:-}" bash "$SERVICE" start
exit 0
