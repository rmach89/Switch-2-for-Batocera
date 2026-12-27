#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Switch 2 (Eglantine / Lichii) installer for Batocera.
#
# Extract the package ZIP anywhere EXCEPT directly into /userdata (for example
# /userdata/Switch-2-for-Batocera-main), then run from that folder:
#   bash Install-Eglantine-Batocera-Compatibility.sh [options]
#
# Options:
#   --no-download     install files only; skip emulator downloads
#   --only LIST       download only these builds (comma separated):
#                     standard,pgo,pokedinner,lichii_standard,lichii_pgo,
#                     orchid_standard,orchid_pgo,fritchii,eden_nx2,
#                     hortensia_standard,hortensia_pgo
#                     (see README before using)
#
# Exit codes: 0 ok, 1 install error, 2 installed but verification failed,
#             3 installed but this Batocera's glibc is too old for the AppImages.
set -u

SOURCE_ROOT="$(cd "$(dirname "$0")" && pwd)"
USERDATA="${USERDATA:-/userdata}"
DEST="$USERDATA/system/add-ons/Switch2"
ES_DEST="$USERDATA/system/configs/emulationstation"
ROM_DIR="$USERDATA/roms/switch2"
BACKUP_DIR="$DEST/install-backups/$(date +%Y%m%d-%H%M%S)"
LOGO_DEST="${LOGO_DEST:-/usr/share/emulationstation/themes/es-theme-carbon/art/logos/switch2.png}"

DO_DOWNLOAD=1; ONLY=""
while (( $# )); do
    case "$1" in
        --no-download) DO_DOWNLOAD=0 ;;
        --only) ONLY="${2:-}"; shift ;;
        --only=*) ONLY="${1#*=}" ;;
        *) printf 'Unknown option: %s\n' "$1" >&2; exit 1 ;;
    esac
    shift
done

log()  { printf '[Installer] %s\n' "$*"; }
warn() { printf '[Installer] WARNING: %s\n' "$*" >&2; }
fail() { printf '[Installer] ERROR: %s\n' "$*" >&2; exit 1; }

[[ -d "$USERDATA/system" ]] || fail "Cannot find $USERDATA/system. Run this on Batocera."

ADDON_SRC="$SOURCE_ROOT/system/add-ons/Switch2"
ES_SRC="$SOURCE_ROOT/system/configs/emulationstation"
for f in "$ADDON_SRC/Launch.sh" "$ADDON_SRC/Switch2-Updater.py" "$SOURCE_ROOT/system/services/switch2" \
         "$ES_SRC/es_systems_switch2.cfg" "$ES_SRC/es_features_switch2.cfg"; do
    [[ -f "$f" ]] || fail "Package file missing: $f (extract the whole ZIP first)."
done

# Extracting the ZIP straight into /userdata would put the package on top of
# the live install: nothing to copy and the old files already overwritten.
if [[ "$(cd "$ADDON_SRC" && pwd -P)" == "$(mkdir -p "$DEST" && cd "$DEST" && pwd -P)" ]]; then
    fail "The package was extracted directly into $USERDATA. Extract it into its own folder (e.g. $USERDATA/Switch-2-for-Batocera-main) and run the installer from there."
fi

# ----------------------------------------- move from the old folder name --
# Earlier versions installed to add-ons/Eglantine. Move that install to
# add-ons/Switch2 so downloaded emulators and settings are kept.
OLD_DEST="$USERDATA/system/add-ons/Eglantine"
# (On exFAT, SBUA's add-ons/eglantine is the same name: that one is handled below.)
if [[ -d "$OLD_DEST" && ! -L "$OLD_DEST" && ! -f "$OLD_DEST/eglantine_config.py" ]]; then
    if [[ -z "$(ls -A "$DEST" 2>/dev/null)" ]]; then
        rmdir "$DEST" 2>/dev/null
        mv "$OLD_DEST" "$DEST" || fail "Could not move $OLD_DEST to $DEST"
        log "Moved the existing install from add-ons/Eglantine to add-ons/Switch2."
    else
        # Both exist: keep the new folder, bring over emulators and settings
        # it doesn't have yet, then remove the old folder.
        for f in "$OLD_DEST"/*.AppImage "$OLD_DEST"/update-backups "$OLD_DEST"/update-info.json \
                 "$OLD_DEST"/updater.conf "$OLD_DEST"/selected-emulator "$OLD_DEST"/settings-state.json; do
            [[ -e "$f" && ! -e "$DEST/$(basename "$f")" ]] && mv "$f" "$DEST/"
        done
        rm -rf "$OLD_DEST"
        log "Merged the old add-ons/Eglantine folder into add-ons/Switch2."
    fi
fi

# ---------------------------------------------------------------- backup --
mkdir -p "$BACKUP_DIR" || fail "Cannot create backup folder $BACKUP_DIR"
# Back up scripts/configs only; AppImages are large and are not replaced here.
find "$DEST" -maxdepth 1 -type f ! -name '*.AppImage' ! -name '*.download' ! -name '.github-token' \
    -exec cp -a {} "$BACKUP_DIR/" \; 2>/dev/null
for name in es_systems_switch2.cfg es_features_switch2.cfg; do
    [[ -f "$ES_DEST/$name" ]] && cp -a "$ES_DEST/$name" "$BACKUP_DIR/"
done
log "Backup of previous scripts/configs: $BACKUP_DIR"
# Keep only the 5 newest install backups.
ls -1dt "$DEST"/install-backups/*/ 2>/dev/null | tail -n +6 | xargs -r rm -rf

# --------------------------------------------------------------- install --
cp -a "$ADDON_SRC/." "$DEST/" || fail "Failed copying add-on files."
# User choices are only created, never overwritten.
[[ -f "$DEST/updater.conf" ]] || cp "$DEST/updater.conf.default" "$DEST/updater.conf"
[[ -f "$DEST/selected-emulator" ]] || printf 'standard\n' > "$DEST/selected-emulator"
chmod +x "$DEST"/*.sh "$DEST"/*.py "$DEST/switch2-manager" 2>/dev/null
for app in "$DEST"/*.AppImage; do [[ -f "$app" ]] && chmod +x "$app"; done
# Old Grok-era leftovers that are no longer used.
rm -f "$DEST/last-auto-update-check"
# Switch 2 Settings was renamed Switch 2 Manager.
rm -f "$DEST/switch2-settings" "$DEST/assets/icon-settings.png"
# SBUA's Switch 2 add-on uses the same EmulationStation system and shortcut names.
# Its keys, firmware, saves and settings are copied over, then its program files go.
if USERDATA="$USERDATA" python3 "$DEST/switch2.py" sbua check 2>/dev/null; then
    log "Taking over from SBUA's Switch 2 add-on (copying its data can take a few minutes)..."
    USERDATA="$USERDATA" python3 "$DEST/switch2.py" sbua take-over "${APPS_SYS:-/usr/share/applications}" 2>&1 \
        | sed 's/^/[Installer]   /'
    [[ ${PIPESTATUS[0]} -eq 0 ]] || fail "SBUA's Switch 2 add-on was left as it is. Free some space and install again."
fi
# Saves go to /userdata/saves/switch2 (existing ones are moved there).
USERDATA="$USERDATA" python3 "$DEST/switch2.py" link-saves 2>&1 | sed 's/^/[install] /' || true

mkdir -p "$ES_DEST" "$ROM_DIR" || fail "Cannot create ES config or ROM folder."
cp -f "$ES_SRC/es_systems_switch2.cfg" "$ES_SRC/es_features_switch2.cfg" "$ES_DEST/" \
    || fail "Failed copying EmulationStation configs."
# A copy for the boot service, in case another add-on's uninstaller removes them.
mkdir -p "$DEST/es" && cp -f "$ES_SRC/es_systems_switch2.cfg" "$ES_SRC/es_features_switch2.cfg" "$DEST/es/"
[[ -f "$ROM_DIR/_info.txt" ]] || cat > "$ROM_DIR/_info.txt" <<'EOF'
Nintendo Switch 2 games (dumped from a console you own).
Accepted: a folder named "Game Name.sw2" containing the extracted game
(base/exefs/main, and optionally updates/<version>/exefs/main), or a
.nsp / .xci / .nup file. Keys and firmware go where Eglantine expects them
(open Eglantine once from the setup menu to install them).
EOF
# Updates and DLC have a folder of their own, so they don't show up as games.
# (Also moves over what is in /userdata/switch2-content, the folder first used.)
USERDATA="$USERDATA" python3 "$DEST/switch2.py" content-folders \
    || warn "Could not create $USERDATA/updates_dlc/switch2-content (for updates and DLC)."
log "Installed add-on to $DEST and ES configs to $ES_DEST"

cp -f "$SOURCE_ROOT/README-INSTALL.txt" "$DEST/" 2>/dev/null
# Online updater for the setup menu's "Update this add-on", and the version
# this package came from (written by install.sh; absent for zip installs).
if [[ -f "$SOURCE_ROOT/install.sh" ]]; then
    cp -f "$SOURCE_ROOT/install.sh" "$DEST/install.sh" && chmod +x "$DEST/install.sh"
fi
if [[ -f "$SOURCE_ROOT/.addon-version" ]]; then
    cp -f "$SOURCE_ROOT/.addon-version" "$DEST/addon-version"
else
    rm -f "$DEST/addon-version"
fi
# Older versions kept a package copy for an F1 "Setup" shortcut; no longer used.
rm -rf "$DEST/package"

# ------------------------------------------------------ boot service ----
# /usr/share is rebuilt from the system image at every boot. Instead of
# copying files there (or saving an overlay), the "switch2" service creates
# symlinks at startup: F1 shortcuts into /usr/share/applications and the
# theme logo into the Carbon theme. Everything it links to lives in /userdata.
APPS_SYS="${APPS_SYS:-/usr/share/applications}"
SERVICE_DIR="$USERDATA/system/services"
SERVICE="$SERVICE_DIR/switch2"
mkdir -p "$SERVICE_DIR"
# Retire the copy-based service from earlier versions of this package.
if [[ -f "$SERVICE_DIR/switch2_shortcuts" ]]; then
    command -v batocera-services >/dev/null 2>&1 && batocera-services disable switch2_shortcuts >/dev/null 2>&1
    rm -f "$SERVICE_DIR/switch2_shortcuts"
fi
cp -f "$SOURCE_ROOT/system/services/switch2" "$SERVICE" && chmod +x "$SERVICE" \
    || fail "Could not install the boot service to $SERVICE"
SERVICE_HINT=1
if command -v batocera-services >/dev/null 2>&1 && batocera-services enable switch2 >/dev/null 2>&1; then
    SERVICE_HINT=""
fi
run_service() { USERDATA="$USERDATA" APPS_SYS="$APPS_SYS" LOGO_DEST="$LOGO_DEST" THEME_ROOTS="${THEME_ROOTS:-}" bash "$SERVICE" "$@"; }
# Replace real files left in /usr/share by earlier versions with links.
for old in "$APPS_SYS"/switch2-*.desktop "$LOGO_DEST"; do
    [[ -f "$old" && ! -L "$old" ]] && rm -f "$old" 2>/dev/null
done

# ---------------------------------------------------------------- python --
PYTHON=""
for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)' 2>/dev/null; then
        PYTHON="$(command -v "$c")"; break
    fi
done
bash -n "$DEST/Launch.sh" || fail "Installed Launch.sh failed syntax check."

RESULT=0
if [[ -z "$PYTHON" ]]; then
    warn "Python 3 not found: emulators cannot be downloaded and ES per-game settings will not apply."
elif (( DO_DOWNLOAD )); then
    log "Downloading any missing emulator builds (this can take a while)..."
    ARGS=(--install-missing)
    [[ -n "$ONLY" ]] && ARGS+=(--only "$ONLY")
    "$PYTHON" "$DEST/Switch2-Updater.py" "${ARGS[@]}"
    case $? in
        0) log "Emulator builds are in place." ;;
        3) RESULT=3; warn "This Batocera's glibc is too old for the Eglantine/Lichii AppImages; nothing was downloaded." ;;
        *) warn "Some builds failed to download (see above). Others were installed. Retry from the setup menu." ;;
    esac
    # The emulators this install chose are "offered": Update everything only brings
    # in builds added to the add-on later (all of them, unless --only picked some).
    for k in eden_nx2 hortensia_standard hortensia_pgo; do
        if [[ -n "$ONLY" || -f "$DEST/$k.AppImage" ]] && ! grep -qx "$k" "$DEST/offered-builds" 2>/dev/null; then
            echo "$k" >> "$DEST/offered-builds"
        fi
    done
fi

# ------------------------------------------------- shortcuts with icons --
USERDATA="$USERDATA" APPS_SYS="$APPS_SYS" LOGO_DEST="$LOGO_DEST" THEME_ROOTS="${THEME_ROOTS:-}" bash "$DEST/switch2-shortcuts.sh" \
    && log "F1 shortcuts: Applications > Eglantine, Lichii, Switch 2 Manager." \
    || warn "Could not create the F1 shortcuts."
run_service start
log "Boot service: $(run_service status)"
run_service status | grep -q 'theme logo links: 0' && warn "No theme logo links were created (cosmetic only)."
if [[ -n "${SERVICE_HINT:-}" ]]; then
    log "Turn on the 'switch2' service (Main menu > System settings > Services) so the"
    log "F1 shortcuts and theme logo are linked back in after every reboot."
fi

# ---------------------------------------------------------------- verify --
log "Running verification..."
if ! bash "$DEST/Eglantine-Compatibility-Check.sh"; then
    (( RESULT == 0 )) && RESULT=2
fi

# Earlier versions of install.sh kept the package in /userdata; nothing uses it.
# (.addon-version = put there by install.sh; .keep = kept on request.)
OLD_PACKAGE="$USERDATA/Switch-2-for-Batocera"
if [[ -f "$OLD_PACKAGE/.addon-version" && ! -f "$OLD_PACKAGE/.keep" && -z "${SWITCH2_KEEP_PACKAGE:-}" ]]; then
    cd / && rm -rf "$OLD_PACKAGE" && log "Removed $OLD_PACKAGE, which is no longer needed."
fi

log "Done. Restart EmulationStation (Main menu > Quit > Restart EmulationStation) or reboot."
log "Game files, keys and firmware are not included and must come from your own console."
exit "$RESULT"
