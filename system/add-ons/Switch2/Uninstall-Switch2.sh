#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Removes the Switch 2 (Eglantine / Lichii) add-on from Batocera.
#
# Always removed: add-on scripts, the ES system and options, F1 shortcuts,
#                 boot service, theme logo.
# Asked first:    downloaded emulator builds (several hundred MB),
#                 your Switch 2 options saved in batocera.conf.
# Never touched:  your games (/userdata/roms/switch2), updates and DLC
#                 (/userdata/updates_dlc/switch2-content), keys, firmware, saves
#                 (/userdata/saves/switch2; the emulators keep links to it)
#                 and emulator settings (~/.local/share/eden, ~/.config/eden).
#
# Options: --yes (no questions; removes emulators, keeps batocera.conf options)
#          --keep-emulators   --remove-settings
set -u

main() {
    local USERDATA="${USERDATA:-/userdata}"
    local DEST="$USERDATA/system/add-ons/Switch2"
    local ES="$USERDATA/system/configs/emulationstation"
    local CONF="$USERDATA/system/batocera.conf"
    local APPS_USER="$USERDATA/system/.local/share/applications"
    local APPS_SYS="${APPS_SYS:-/usr/share/applications}"
    local SERVICES="$USERDATA/system/services"
    local LOGO="${LOGO_DEST:-/usr/share/emulationstation/themes/es-theme-carbon/art/logos/switch2.png}"
    local YES=0 KEEP_EMU="" RM_SETTINGS=""
    while (( $# )); do
        case "$1" in
            --yes|--ignore-warning) YES=1 ;;   # --ignore-warning: BUA and SBUA's "no questions"
            --keep-emulators) KEEP_EMU=1 ;;
            --remove-settings) RM_SETTINGS=1 ;;
            *) echo "Unknown option: $1"; return 1 ;;
        esac
        shift
    done

    local UI=text
    if (( ! YES )); then
        if command -v dialog >/dev/null 2>&1; then UI=dialog
        elif command -v whiptail >/dev/null 2>&1; then UI=whiptail; fi
    fi
    ask() {   # ask <question> <default y|n>
        (( YES )) && { [[ "$2" == y ]]; return; }
        if [[ $UI != text ]]; then
            local extra=(); [[ "$2" == n ]] && extra=(--defaultno)
            if [[ ! -t 0 && "$(type -t "$UI")" == file ]] && { : </dev/tty; } 2>/dev/null; then
                # piped from curl: the keyboard is the terminal, not the pipe
                $UI --title "Uninstall Switch 2" "${extra[@]}" --yesno "$1" 14 72 </dev/tty >/dev/tty
            else
                $UI --title "Uninstall Switch 2" "${extra[@]}" --yesno "$1" 14 72
            fi
        else
            local a; read -r -p "$(printf '%b' "$1") [$( [[ $2 == y ]] && echo Y/n || echo y/N )] " a
            [[ -z "$a" ]] && a="$2"; [[ "$a" == [yY]* ]]
        fi
    }

    if [[ ! -d "$DEST" && ! -d "$USERDATA/system/add-ons/Eglantine" && ! -f "$ES/es_systems_switch2.cfg" ]]; then
        echo "The Switch 2 add-on is not installed."; return 0
    fi

    ask "Remove the Nintendo Switch 2 add-on?\n\nYour games, keys, firmware and saves are NOT deleted." y || { echo "Cancelled."; return 0; }
    [[ -z "$KEEP_EMU" ]] && { ask "Also delete the downloaded emulator builds and their backups?\n(frees several hundred MB)" y && KEEP_EMU=0 || KEEP_EMU=1; }
    [[ -z "$RM_SETTINGS" ]] && { ask "Also remove your Switch 2 options from batocera.conf?\n(chosen build, per-game graphics settings)" n && RM_SETTINGS=1 || RM_SETTINGS=0; }

    clear 2>/dev/null || true
    echo "[Uninstall] Removing EmulationStation system and options..."
    rm -f "$ES/es_systems_switch2.cfg" "$ES/es_features_switch2.cfg"

    echo "[Uninstall] Removing the Switch 2 Apps folder from the game list..."
    USERDATA="$USERDATA" python3 "$DEST/switch2.py" es-apps --remove 2>/dev/null || true
    echo "[Uninstall] Removing the Switch 2 artwork made for your themes..."
    USERDATA="$USERDATA" python3 "$DEST/switch2.py" theme-art --remove 2>/dev/null || true
    # Our wireless GameCube controller list and button setup; another app's (Omakasera) stay as they are.
    USERDATA="$USERDATA" python3 "$DEST/switch2_gamecube.py" remove 2>/dev/null \
        || rm -f "$USERDATA/system/configs/switch2-gamecube/switch2.json"
    rm -f "$USERDATA/system/logs/switch2-gamecube.log"
    echo "[Uninstall] Removing F1 menu shortcuts, theme logo link and boot service..."
    # The service's own "stop" removes the symlinks it made in /usr/share.
    if [[ -f "$SERVICES/switch2" ]]; then
        USERDATA="$USERDATA" APPS_SYS="$APPS_SYS" LOGO_DEST="$LOGO" THEME_ROOTS="${THEME_ROOTS:-}" bash "$SERVICES/switch2" stop
    fi
    local svc
    for svc in switch2 switch2_shortcuts; do
        if [[ -f "$SERVICES/$svc" ]]; then
            command -v batocera-services >/dev/null 2>&1 && batocera-services disable "$svc" >/dev/null 2>&1
            rm -f "$SERVICES/$svc"
        fi
    done
    rm -f "$APPS_USER"/switch2-*.desktop
    # Leftover links (or copies from older versions) of our shortcuts.
    rm -f "$APPS_SYS"/switch2-*.desktop 2>/dev/null

    # The installer's note in the ROM folder (games themselves are never touched).
    rm -f "$USERDATA/roms/switch2/_info.txt"
    # The updates and DLC folders, only if they are empty.
    CONTENT="$USERDATA/updates_dlc/switch2-content"
    rmdir "$CONTENT/updates" "$CONTENT/dlc" 2>/dev/null
    [[ -d "$CONTENT/updates" || -d "$CONTENT/dlc" ]] || rm -f "$CONTENT/info.txt"
    rmdir "$CONTENT" "$USERDATA/updates_dlc" 2>/dev/null
    [[ -L "$LOGO" ]] && rm -f "$LOGO"

    if (( RM_SETTINGS )) && [[ -f "$CONF" ]]; then
        echo "[Uninstall] Removing switch2 options from batocera.conf (backup: batocera.conf.switch2-bak)..."
        cp -a "$CONF" "$CONF.switch2-bak"
        grep -v -e '^switch2\.' -e '^switch2\[' "$CONF.switch2-bak" > "$CONF.tmp"
        # 1 = no other lines were in it; only above 1 is an error
        (( $? <= 1 )) && mv "$CONF.tmp" "$CONF"
    fi

    # Leftover folder from versions that installed to add-ons/Eglantine.
    local OLD_DEST="$USERDATA/system/add-ons/Eglantine"
    if [[ -d "$OLD_DEST" && ! -L "$OLD_DEST" ]]; then
        if [[ ! -d "$DEST" ]]; then
            mv "$OLD_DEST" "$DEST"
        else
            rm -rf "$OLD_DEST"
        fi
    fi
    if [[ -d "$DEST" ]]; then
        if (( KEEP_EMU )); then
            echo "[Uninstall] Removing add-on scripts; keeping emulator builds in $DEST"
            find "$DEST" -mindepth 1 -maxdepth 1 ! -name '*.AppImage' ! -name 'update-backups' \
                ! -name 'update-info.json' -exec rm -rf {} +
        else
            echo "[Uninstall] Removing $DEST (scripts and emulator builds)..."
            rm -rf "$DEST"
        fi
    fi

    echo
    echo "[Uninstall] Done. Restart EmulationStation to remove the system from the menu."
    echo "[Uninstall] Kept: $USERDATA/roms/switch2 and the emulator's keys, firmware, saves and settings."
    (( ! YES )) && [[ -t 0 && -t 1 ]] && read -r -p "Press Enter to close..." _
    # In the BUA and SBUA apps this only asks them to restart EmulationStation when they close.
    case "$(type -P killall)" in */bua_bin.*) killall -9 emulationstation ;; esac
    return 0
}

# Everything runs inside main(), which bash reads in full before running, so
# the script can safely delete its own folder.
main "$@"
exit $?
