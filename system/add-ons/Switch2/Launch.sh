#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Switch 2 launcher for Batocera (Eglantine / PokeDinner / Orchid / Lichii /
# Fritchii). switch2-launch.py runs it with the game (a .sw2 folder, or a
# .nsp/.xci/.nup file) and SWITCH2_BUILD, SWITCH2_PLAYERS and SWITCH2_RUN set;
# it also works on its own:  bash Launch.sh <game>
# For folders this resolves the game's exefs/main.
#
# Output goes to /userdata/system/logs/switch2-launch.log (last run only).
set -u

ADDON_DIR="${EGLANTINE_ADDON_DIR:-/userdata/system/add-ons/Switch2}"
BATOCERA_CONF="${BATOCERA_CONF:-/userdata/system/batocera.conf}"
BUILD_FILE="$ADDON_DIR/selected-emulator"
SETTINGS_HELPER="$ADDON_DIR/eglantine-settings.py"
PADS_HELPER="$ADDON_DIR/switch2-pads.py"
UPDATER="$ADDON_DIR/Switch2-Updater.py"
UPDATER_CONF="$ADDON_DIR/updater.conf"
CHECK_STAMP="$ADDON_DIR/last-auto-update-check"
LOG_DIR="${SWITCH2_LOG_DIR:-/userdata/system/logs}"
LOG_FILE="$LOG_DIR/switch2-launch.log"

mkdir -p "$LOG_DIR" 2>/dev/null && exec > >(tee "$LOG_FILE") 2>&1

ROM_INPUT="${1:-}"
ROM_INPUT="${ROM_INPUT%/}"

log()  { printf '[Switch2] %s\n' "$*"; }
warn() { printf '[Switch2] WARNING: %s\n' "$*"; }
fail() { printf '[Switch2] ERROR: %s\n' "$*"; exit 1; }

log "$(date '+%F %T') launch: $ROM_INPUT"
BATOCERA_VERSION="$(head -n 1 /usr/share/batocera/batocera.version 2>/dev/null || true)"
log "Batocera version: ${BATOCERA_VERSION:-unknown}; arch: $(uname -m)"

[[ -n "$ROM_INPUT" ]] || fail "No game path received from EmulationStation."
[[ -e "$ROM_INPUT" ]] || fail "Game path does not exist: $ROM_INPUT"

# ---------------------------------------------------------------- python --
PYTHON=""
for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 &&
       "$candidate" -c 'import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)' >/dev/null 2>&1; then
        PYTHON="$(command -v "$candidate")"
        break
    fi
done

# ---------------------------------------------------- batocera.conf read --
# ES writes per-game keys as  switch2["<rom file name>"].key=value
# and system keys as          switch2.key=value
# Only lines that start with the key count (commented-out lines are ignored).
conf_get() {   # conf_get <key>  -> per-game value, else system value, else empty
    local key="$1" game_name val=""
    [[ -r "$BATOCERA_CONF" ]] || return 0
    game_name="$(basename "$ROM_INPUT")"
    val="$(awk -v p="switch2[\"$game_name\"].$key=" \
        'index($0, p) == 1 { v = substr($0, length(p) + 1) } END { print v }' "$BATOCERA_CONF")"
    if [[ -z "$val" || "$val" == auto || "$val" == default ]]; then
        val="$(awk -v p="switch2.$key=" \
            'index($0, p) == 1 { v = substr($0, length(p) + 1) } END { print v }' "$BATOCERA_CONF")"
    fi
    [[ "$val" == auto || "$val" == default ]] && val=""
    printf '%s' "$val" | tr -d '\r'
}

# ----------------------------------------------------------- build choice --
# switch2-launch.py works it out from ES's Emulator choice; on its own, the
# older Emulator build option and the default from Switch 2 Manager count.
BUILD="${SWITCH2_BUILD:-}"
[[ -z "$BUILD" ]] && BUILD="$(conf_get core)"
[[ -z "$BUILD" ]] && BUILD="$(conf_get eglantine_build)"
if [[ -z "$BUILD" && -r "$BUILD_FILE" ]]; then
    BUILD="$(tr -d '[:space:]' < "$BUILD_FILE")"
fi
BUILD="$(printf '%s' "${BUILD:-standard}" | tr -d '[:space:]' | tr '[:upper:]' '[:lower:]' | tr '-' '_')"

case "$BUILD" in
    standard)        APP="eglantine_standard.AppImage" ;;
    pgo)             APP="eglantine_pgo.AppImage" ;;
    pokedinner|poke_dinner) BUILD=pokedinner; APP="eglantine_pokedinner.AppImage" ;;
    lichii_standard|lichii) BUILD=lichii_standard; APP="lichii_standard.AppImage" ;;
    lichii_pgo)      APP="lichii_pgo.AppImage" ;;
    orchid_standard|orchid) BUILD=orchid_standard; APP="orchid_standard.AppImage" ;;
    orchid_pgo)      APP="orchid_pgo.AppImage" ;;
    fritchii)        APP="fritchii.AppImage" ;;
    eden_nx2|edennx2) BUILD=eden_nx2; APP="eden_nx2.AppImage" ;;
    hortensia_standard) APP="hortensia_standard.AppImage" ;;
    hortensia_pgo|hortensia) BUILD=hortensia_pgo; APP="hortensia_pgo.AppImage" ;;  # Linux has only the PGO build
    *) warn "Unknown build '$BUILD'; using Eglantine Standard."; BUILD=standard; APP="eglantine_standard.AppImage" ;;
esac
EMULATOR="$ADDON_DIR/$APP"
log "Selected build: $BUILD ($APP)"

# ----------------------------------------------------------- glibc guard --
# Eglantine and Lichii AppImages both need glibc >= 2.39. Detect only; this
# never installs or changes system libraries.
glibc_version() {
    local v=""
    v="$(getconf GNU_LIBC_VERSION 2>/dev/null | grep -oE '[0-9]+\.[0-9]+' | head -n 1)"
    [[ -z "$v" && -n "$PYTHON" ]] && v="$("$PYTHON" -c 'import os;print(os.confstr("CS_GNU_LIBC_VERSION").split()[-1])' 2>/dev/null)"
    [[ -z "$v" ]] && command -v ldd >/dev/null 2>&1 && v="$(ldd --version 2>/dev/null | head -n 1 | grep -oE '[0-9]+\.[0-9]+' | tail -n 1)"
    printf '%s' "$v"
}
GLIBC_VER="$(glibc_version)"
if [[ -z "$GLIBC_VER" ]]; then
    warn "Could not detect glibc version; trying to launch anyway."
elif [[ "$(printf '%s\n' 2.39 "$GLIBC_VER" | sort -V | head -n 1)" != "2.39" ]]; then
    fail "This Batocera has glibc $GLIBC_VER; Eglantine/Lichii AppImages need 2.39 or newer. A newer Batocera release is required. No system files were changed."
else
    log "glibc $GLIBC_VER (needs 2.39+): OK"
fi

# --------------------------------------------- optional daily auto-update --
AUTO_UPDATE=0
[[ -r "$UPDATER_CONF" ]] && AUTO_UPDATE="$(awk -F= '$1=="auto_update"{print $2}' "$UPDATER_CONF" | tr -d '[:space:]')"
if [[ "${AUTO_UPDATE:-0}" == 1 && -n "$PYTHON" && -f "$UPDATER" ]]; then
    TODAY="$(date +%F)"
    if [[ "$(cat "$CHECK_STAMP" 2>/dev/null)" != "$TODAY" ]]; then
        printf '%s\n' "$TODAY" > "$CHECK_STAMP"
        log "Daily update check for $BUILD..."
        # Only the build being launched, so a launch never waits on all five.
        timeout 600 "$PYTHON" "$UPDATER" --auto --only "$BUILD" \
            || warn "Update check failed or offline; continuing with the installed build."
    fi
fi

[[ -f "$EMULATOR" ]] || fail "Not installed: $EMULATOR. Download it with ${UPDATE_WITH:=$([[ -s "$ADDON_DIR/managed-by" ]] && echo "an update in $(head -n 1 "$ADDON_DIR/managed-by")" || echo "Switch 2 Manager > Update everything")}, or: python3 $UPDATER --install-missing --only $BUILD"
[[ -x "$EMULATOR" ]] || chmod +x "$EMULATOR" 2>/dev/null || fail "Cannot make executable: $EMULATOR"

# ------------------------------------------------------------ game path --
GAME_PATH=""
if [[ -d "$ROM_INPUT" ]]; then
    mapfile -t MAIN_FILES < <(find "$ROM_INPUT" -type f -path '*/exefs/main' 2>/dev/null)
    (( ${#MAIN_FILES[@]} > 0 )) || fail "No exefs/main found under: $ROM_INPUT"
    UPDATE_FILES=(); BASE_FILES=(); OTHER_FILES=()
    for c in "${MAIN_FILES[@]}"; do
        case "$c" in
            */updates/*/exefs/main) UPDATE_FILES+=("$c") ;;
            */base/exefs/main)      BASE_FILES+=("$c") ;;
            *)                      OTHER_FILES+=("$c") ;;
        esac
    done
    PREFER="$(conf_get eglantine_prefer_base)"
    if [[ "$PREFER" != 1 ]] && (( ${#UPDATE_FILES[@]} > 0 )); then
        GAME_PATH="$(printf '%s\n' "${UPDATE_FILES[@]}" | sort -V | tail -n 1)"
    elif (( ${#BASE_FILES[@]} > 0 )); then
        GAME_PATH="${BASE_FILES[0]}"
    elif (( ${#OTHER_FILES[@]} > 0 )); then
        GAME_PATH="${OTHER_FILES[0]}"
    else
        GAME_PATH="$(printf '%s\n' "${UPDATE_FILES[@]}" | sort -V | tail -n 1)"
    fi
else
    GAME_PATH="$ROM_INPUT"
fi
[[ -f "$GAME_PATH" ]] || fail "Resolved game file not found: $GAME_PATH"
log "Launching: $GAME_PATH"

# ------------------------------------------- first start: Eden's data --
# A build that moved off Eden's folder asks on its first start whether to import
# Eden's data, in a window that can open behind the game and leave it looking
# frozen. From EmulationStation there's no mouse to answer it, so copy Eden's
# data (the emulators' own recommended choice; Eden's folder stays as it is).
if [[ -n "$PYTHON" ]] && "$PYTHON" "$ADDON_DIR/switch2.py" first-start "$BUILD" check 2>/dev/null; then
    log "First start of $BUILD: copying Eden's data to its own folder (keys, firmware, saves, settings)..."
    if out="$("$PYTHON" "$ADDON_DIR/switch2.py" first-start "$BUILD" auto 2>&1)"; then log "$out"
    else warn "$out"; fi
fi

# ------------------------------------------------- per-game ES settings --
# Each emulator keeps its own folder now (eglantine, lichii, orchid, fritchii,
# eden-nx2, hortensia; older builds still use Eden's "eden"): switch2.py works
# out which one this build uses. Settings go into its config file once the
# emulator has made it, so a first start always gets the emulator's defaults.
QT_CONFIG=""
[[ -n "$PYTHON" ]] && QT_CONFIG="$("$PYTHON" "$ADDON_DIR/switch2.py" qt-config "$BUILD" 2>/dev/null)"
[[ -z "$QT_CONFIG" ]] && QT_CONFIG="/userdata/system/.config/eden/qt-config.ini"
FOLDER="$(basename "$(dirname "$QT_CONFIG")")"
log "Emulator folder: $FOLDER ($QT_CONFIG)"
SETTINGS_ENV=(EGLANTINE_QT_CONFIG="$QT_CONFIG" SWITCH2_SETTINGS_STATE="settings-state-$FOLDER.json")
if [[ "$FOLDER" == eden && -n "$PYTHON" ]]; then
    case "$BUILD" in
        standard|pgo|lichii_standard|lichii_pgo)
            log "This build moves to its own folder on its first start and may ask to import your Eden data (Bring your data along): choose Import to keep keys, saves and settings." ;;
    esac
fi
if [[ ! -f "$QT_CONFIG" ]]; then
    log "$FOLDER has no config file yet ($QT_CONFIG); ES settings apply from the next start."
elif [[ -n "$PYTHON" && -f "$SETTINGS_HELPER" ]]; then
    env "${SETTINGS_ENV[@]}" "$PYTHON" "$SETTINGS_HELPER" "$ROM_INPUT" || warn "Settings helper failed; continuing with emulator defaults."
else
    warn "Python 3 or settings helper missing; ES per-game settings not applied."
fi

# ------------------------------------------------------------------ saves --
# The emulator's save folder is a link to /userdata/saves/switch2 (eden, shared
# by every build, or fritchii for Fritchii), so saves stay with Batocera's.
if [[ -n "$PYTHON" ]]; then
    "$PYTHON" "$ADDON_DIR/switch2.py" link-saves "$BUILD" | sed 's/^/[Switch2] /' \
        || warn "Could not link the saves folder; saves stay in the emulator's own folder."
fi

# ------------------------------------------------------------ controllers --
# The controllers set up in Batocera, written into the emulator's config,
# unless the game or system is set to keep the emulator's own (CONTROLLERS).
PADS="$(conf_get switch2_controllers)"
if [[ "$PADS" == emulator ]]; then
    log "Controllers: the emulator's own setup (CONTROLLERS is set to keep it)."
    [[ -n "$PYTHON" && -f "$QT_CONFIG" ]] && env "${SETTINGS_ENV[@]}" "$PYTHON" "$PADS_HELPER" --own
elif [[ ! -f "$QT_CONFIG" ]]; then
    log "Controllers: $FOLDER has no config file yet; set up from the next start."
elif [[ -n "$PYTHON" && -f "$PADS_HELPER" ]]; then
    env "${SETTINGS_ENV[@]}" "$PYTHON" "$PADS_HELPER" "$ROM_INPUT"
    case $? in
        # The mapping uses EmulationStation's button numbers, which SDL gives without HIDAPI. The emulators
        # turn it on again for Joy-Cons and the Pro Controller, unless those two are set here as well.
        0) export SDL_JOYSTICK_HIDAPI=0 SDL_JOYSTICK_HIDAPI_JOY_CONS=0 SDL_JOYSTICK_HIDAPI_SWITCH=0 ;;
        3) ;;
        *) warn "Controller setup failed; continuing with the emulator's own." ;;
    esac
fi

# ------------------------------------------------------------ runtime env --
# AppImages need FUSE; fall back to extract-and-run when it is unavailable.
if [[ ! -e /dev/fuse ]] || { ! command -v fusermount >/dev/null 2>&1 && ! command -v fusermount3 >/dev/null 2>&1; }; then
    warn "FUSE not available; using APPIMAGE_EXTRACT_AND_RUN (slower first start)."
    export APPIMAGE_EXTRACT_AND_RUN=1
fi

# In a process group of its own, so the exit hotkey (switch2-launch.py stop)
# ends the emulator and everything the AppImage started.
setsid "$EMULATOR" -f "$GAME_PATH" &
GAME_PID=$!
[[ -n "${SWITCH2_RUN:-}" ]] && printf '{"pid": %d, "stopped": false}\n' "$GAME_PID" > "$SWITCH2_RUN" 2>/dev/null
trap 'kill -TERM -- "-$GAME_PID" 2>/dev/null' TERM INT
wait "$GAME_PID"
STATUS=$?
# wait returns early when a signal arrives; then wait for the game itself
while kill -0 "$GAME_PID" 2>/dev/null; do wait "$GAME_PID"; STATUS=$?; done
log "Emulator exited with status $STATUS"
exit "$STATUS"
