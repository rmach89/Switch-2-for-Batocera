#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Opens Eglantine or Lichii from the F1 menu, asking which build first.
#   switch2-open.sh eglantine    Standard / PGO / PokeDinner / Orchid / Orchid PGO / Eden NX2
#   switch2-open.sh lichii       Standard / PGO / Fritchii / Hortensia PGO
# From EmulationStation's Switch 2 Apps (SWITCH2_FOREGROUND=1) each emulator has
# its own entry instead, so eglantine and lichii are only their Standard and PGO:
#   switch2-open.sh eglantine|pokedinner|orchid|eden_nx2|lichii|fritchii|hortensia
# Only installed builds are offered; with just one installed it opens directly.
# Uses a zenity/yad window when available, otherwise a small terminal menu.
set -u
DEST="${EGLANTINE_ADDON_DIR:-/userdata/system/add-ons/Switch2}"
FAMILY="${1:-eglantine}"
MODE="${2:-}"

ICON="$DEST/assets/icon-$FAMILY.png"
case "${SWITCH2_FOREGROUND:-0}:$FAMILY" in
    1:eglantine)  TITLE="Eglantine"; FILES=(eglantine_standard eglantine_pgo); LABELS=("Standard" "PGO (faster on most CPUs)") ;;
    1:lichii)     TITLE="Lichii"; FILES=(lichii_standard lichii_pgo); LABELS=("Standard" "PGO (faster on most CPUs)") ;;
    *:orchid)     TITLE="Orchid"; FILES=(orchid_standard orchid_pgo); LABELS=("Standard" "PGO (faster on most CPUs)") ;;
    *:hortensia)  TITLE="Hortensia"; FILES=(hortensia_standard hortensia_pgo); LABELS=("Standard" "PGO") ;;
    *:pokedinner) TITLE="PokeDinner"; FILES=(eglantine_pokedinner); LABELS=("PokeDinner") ;;
    *:eden_nx2)   TITLE="Eden NX2"; FILES=(eden_nx2); LABELS=("Eden NX2") ;;
    *:fritchii)   TITLE="Fritchii"; FILES=(fritchii); LABELS=("Fritchii") ;;
    *:eglantine) TITLE="Eglantine"
               FILES=(eglantine_standard eglantine_pgo eglantine_pokedinner orchid_standard orchid_pgo eden_nx2)
               LABELS=("Standard" "PGO (faster on most CPUs)" "PokeDinner" "Orchid (fork, AMD fixes)" "Orchid PGO"
                       "Eden NX2 (own keys, mod store)") ;;
    *:lichii)  TITLE="Lichii"
               FILES=(lichii_standard lichii_pgo fritchii hortensia_pgo)
               LABELS=("Standard" "PGO (faster on most CPUs)" "Fritchii (fork, own keys and saves)"
                       "Hortensia PGO (older Lichii + frameskip, Pokopia fix)") ;;
    *) echo "Usage: $0 eglantine|pokedinner|orchid|eden_nx2|lichii|fritchii|hortensia"; exit 2 ;;
esac
[[ -f "$ICON" ]] || ICON="$DEST/assets/icon-switch2.png"

# yad first: it shows each build's icon (zenity's lists can't show pictures) and
# Switch 2 Manager uses it too; zenity only when yad is missing.
GUI=""
command -v yad >/dev/null 2>&1 && GUI=yad
[[ -z "$GUI" ]] && command -v zenity >/dev/null 2>&1 && GUI=zenity
# Every yad window gets this emulator's icon and the name of its F1 shortcut, which
# is how Batocera's desktop matches windows to icons. As X11 windows they carry the
# icon themselves; KDE Plasma shows a "W" for Wayland windows it can't match.
# Opened from EmulationStation (Switch 2 Apps), the controller works them too.
case "$FAMILY" in lichii|fritchii|hortensia) WM_NAME=switch2-lichii ;; *) WM_NAME=switch2-eglantine ;; esac
YAD_PROGRAM="$(type -P yad)"
if [[ -n "$YAD_PROGRAM" ]]; then
    yad() {
        (
            [[ -n "${DISPLAY:-}" ]] && export GDK_BACKEND="${GDK_BACKEND:-x11,*}"
            set -- --class="$WM_NAME" --name="$WM_NAME" --window-icon="$ICON" "$@"
            if [[ "${SWITCH2_FOREGROUND:-0}" == 1 ]]; then
                PAD_NAME="$WM_NAME" exec python3 "$DEST/pad.py" "$YAD_PROGRAM" "$@"
            fi
            exec -a "$WM_NAME" "$YAD_PROGRAM" "$@"
        )
    }
fi
TUI=text
command -v dialog >/dev/null 2>&1 && TUI=dialog
[[ $TUI == text ]] && command -v whiptail >/dev/null 2>&1 && TUI=whiptail

AVAIL=()
for i in "${!FILES[@]}"; do
    [[ -f "$DEST/${FILES[$i]}.AppImage" ]] && AVAIL+=("$i")
done

# No pop-up program and not yet in a terminal: reopen inside one so the
# question (or message) can be shown.
if [[ -z "$GUI" && "$MODE" != --in-terminal ]] && (( ${#AVAIL[@]} != 1 )); then
    exec "$DEST/switch2-terminal.sh" "$0" "$FAMILY" --in-terminal
fi

build_of() {   # file name -> build name
    case "$1" in
        eglantine_standard) echo standard ;;
        eglantine_pgo) echo pgo ;;
        eglantine_pokedinner) echo pokedinner ;;
        *) echo "$1" ;;
    esac
}

message() {
    if [[ -n "$GUI" ]]; then
        $GUI --info --title="$TITLE" --text="$1" --width=380 2>/dev/null
    elif [[ $TUI != text ]]; then
        $TUI --title "$TITLE" --msgbox "$1" 12 64
    else
        printf '\n%s\n\n' "$1"; read -r -p "Press Enter to close..." _
    fi
}

choose() {   # prints the chosen index
    local opts=() i c
    if [[ "$GUI" == zenity ]]; then
        for i in "${AVAIL[@]}"; do opts+=("$i" "${LABELS[$i]}"); done
        zenity --list --title="$TITLE" --text="Which $TITLE build do you want to open?" \
            --column="#" --column="Build" --hide-column=1 --print-column=1 \
            --width=400 --height=320 "${opts[@]}" 2>/dev/null
    elif [[ "$GUI" == yad ]]; then
        # each build's own icon beside its name (switch2.py takes it from the AppImage and keeps it)
        local builds=() icons=()
        for i in "${AVAIL[@]}"; do builds+=("$(build_of "${FILES[$i]}")"); done
        mapfile -t icons < <(python3 "$DEST/switch2.py" build-icons "${builds[@]}" 2>/dev/null)
        local n=0
        for i in "${AVAIL[@]}"; do opts+=("$i" "${icons[$n]:-}" "${LABELS[$i]}"); n=$((n+1)); done
        yad --list --title="$TITLE" --text="Which $TITLE build do you want to open?" \
            --column="#" --column=":IMG" --column="Build" --hide-column=1 --print-column=1 --separator="" \
            --width=560 --height=340 "${opts[@]}" 2>/dev/null
    elif [[ $TUI != text ]]; then
        for i in "${AVAIL[@]}"; do opts+=("$i" "${LABELS[$i]}"); done
        $TUI --title "$TITLE" --menu "Which $TITLE build do you want to open?" 16 64 6 \
            "${opts[@]}" 3>&1 1>&2 2>&3
    else
        printf '\n%s - which build?\n' "$TITLE" >&2
        local n=1
        for i in "${AVAIL[@]}"; do printf '  %d) %s\n' "$n" "${LABELS[$i]}" >&2; n=$((n+1)); done
        read -r -p "Choose [1-${#AVAIL[@]}]: " c || return 1
        [[ "$c" =~ ^[0-9]+$ ]] && (( c >= 1 && c <= ${#AVAIL[@]} )) || return 1
        printf '%s' "${AVAIL[$((c-1))]}"
    fi
}

# Orchid, Eden NX2 and the others without a bundled icon: the one from their AppImage
if [[ "$ICON" == "$DEST/assets/icon-switch2.png" && ${#AVAIL[@]} -gt 0 ]]; then
    own="$(python3 "$DEST/switch2.py" build-icons "$(build_of "${FILES[${AVAIL[0]}]}")" 2>/dev/null | head -n 1)"
    [[ -f "$own" ]] && ICON="$own"
fi

if (( ${#AVAIL[@]} == 0 )); then
    APP="$(head -n 1 "$DEST/managed-by" 2>/dev/null)"
    if [[ -n "$APP" ]]; then
        message "No $TITLE build is installed yet.

Install or update Switch 2 again in $APP,
which downloads the emulators."
    else
        message "No $TITLE build is installed yet.

Open Switch 2 Manager (F1 > Applications) and choose
Update everything, which downloads the emulators."
    fi
    exit 1
fi

if (( ${#AVAIL[@]} == 1 )); then
    PICK="${AVAIL[0]}"
else
    PICK="$(choose)" || exit 0
    PICK="$(printf '%s' "$PICK" | tr -d '[:space:]|')"
    [[ -n "$PICK" ]] || exit 0
fi
APP="$DEST/${FILES[$PICK]}.AppImage"

# Same glibc check as the game launcher (detect only, never changes the system).
GLIBC="$(getconf GNU_LIBC_VERSION 2>/dev/null | grep -oE '[0-9]+\.[0-9]+' | head -n 1)"
if [[ -n "$GLIBC" && "$(printf '%s\n' 2.39 "$GLIBC" | sort -V | head -n 1)" != 2.39 ]]; then
    message "$TITLE needs glibc 2.39 or newer; this Batocera has $GLIBC. A newer Batocera release is required."
    exit 1
fi

[[ -x "$APP" ]] || chmod +x "$APP" 2>/dev/null
if [[ ! -e /dev/fuse ]] || { ! command -v fusermount >/dev/null 2>&1 && ! command -v fusermount3 >/dev/null 2>&1; }; then
    export APPIMAGE_EXTRACT_AND_RUN=1
fi
LOG_DIR="${SWITCH2_LOG_DIR:-/userdata/system/logs}"
mkdir -p "$LOG_DIR" 2>/dev/null
# Detach so closing the menu/terminal does not close the emulator.
# saves live in /userdata/saves/switch2, also when playing from the emulator window
BUILD="$(build_of "${FILES[$PICK]}")"
: >"$LOG_DIR/switch2-desktop.log"
# First start after the move off Eden's folder: the emulator would ask whether to
# import Eden's data in a window that can open behind it (it then looks frozen),
# so ask here first.
if python3 "$DEST/switch2.py" first-start "$BUILD" check 2>/dev/null; then
    how=""
    NAME="${LABELS[$PICK]%% (*}"
    case "$NAME" in Standard) NAME="$TITLE" ;; PGO) NAME="$TITLE PGO" ;; esac
    if command -v yad >/dev/null 2>&1; then
        yad --title="$NAME" --center --width=600 \
            --text="$(printf '<b>%s is starting for the first time</b>\n\nIt keeps its own folder now. Bring your Eden data along (keys, firmware, saves and\nsettings)? Copying leaves Eden'"'"'s folder as it is.' "$NAME")" \
            --button="Ask in the emulator:2" --button="Start fresh:1" --button="Copy my Eden data:0"
        case $? in 0) how=copy ;; 1) how=fresh ;; esac
    fi
    if [[ -n "$how" ]]; then
        out="$(python3 "$DEST/switch2.py" first-start "$BUILD" "$how" 2>&1)"; rc=$?
        printf '%s\n' "$out" >>"$LOG_DIR/switch2-desktop.log"
        if (( rc != 0 )) && command -v yad >/dev/null 2>&1; then
            yad --title="$NAME" --center --width=560 --button=OK:0 \
                --text="$(printf 'Eden'"'"'s data couldn'"'"'t be copied:\n%s\n\nThe emulator will ask itself. If it looks frozen, its question is behind it: press Alt+Tab.' "$out")"
        fi
    fi
fi
python3 "$DEST/switch2.py" link-saves "$BUILD" >>"$LOG_DIR/switch2-desktop.log" 2>&1 || true
# From EmulationStation: wait for the window to close, so ES comes back afterwards.
if [[ "${SWITCH2_FOREGROUND:-0}" == 1 ]]; then
    "$APP" </dev/null >>"$LOG_DIR/switch2-desktop.log" 2>&1
    exit 0
fi
setsid "$APP" </dev/null >>"$LOG_DIR/switch2-desktop.log" 2>&1 &
exit 0
