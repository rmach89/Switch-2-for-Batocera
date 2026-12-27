#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Switch 2 for Batocera - one-line installer.
#
#   curl -fsSL https://raw.githubusercontent.com/rmach89/Switch-2-for-Batocera/main/install.sh | bash
#
# If the repo is private (needs a read-only GitHub token, see README):
#   read -rs GH_TOKEN && export GH_TOKEN
#   curl -fsSL -H "Authorization: Bearer $GH_TOKEN" -H "Accept: application/vnd.github.raw" \
#     https://api.github.com/repos/rmach89/Switch-2-for-Batocera/contents/install.sh | bash
#
# Options go after "bash -s --", for example:
#   ... | bash -s -- --only pgo,lichii_pgo     install only these builds
#   ... | bash -s -- --all                     install all builds (the default)
#   ... | bash -s -- --no-download             scripts only, no emulators
#   ... | bash -s -- --update                  update the add-on itself; keeps
#                                              settings and downloaded emulators
#   ... | bash -s -- --check                   is a newer add-on version out?
#                                              (exit 0 = up to date, 10 = update)
#   ... | bash -s -- --menu                    the old text setup menu instead
# With no options it installs the add-on and all builds, with no questions;
# everything after that is in Switch 2 Manager (F1).
#
# The token is only used for these downloads. It is never written to disk
# or shown in output.
set -euo pipefail

REPO="${SWITCH2_REPO:-rmach89/Switch-2-for-Batocera}"
BRANCH="${SWITCH2_BRANCH:-main}"
# Where --download-only and --menu keep the package; other installs run from a temporary folder.
TARGET="${SWITCH2_TARGET:-/userdata/Switch-2-for-Batocera}"
TOKEN="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
USERDATA="${USERDATA:-/userdata}"
VERSION_FILE="$USERDATA/system/add-ons/Switch2/addon-version"

say()  { printf '[Switch2 install] %s\n' "$*"; }
fail() { printf '[Switch2 install] ERROR: %s\n' "$*" >&2; exit 1; }

[[ -d /userdata/system || -n "${SWITCH2_TARGET:-}" ]] || fail "Run this on Batocera (no /userdata/system found)."
command -v curl >/dev/null 2>&1 || fail "curl is not available."
command -v tar  >/dev/null 2>&1 || fail "tar is not available."

INSTALLER_ARGS=()
MODE=direct
while (( $# )); do
    case "$1" in
        --menu)         MODE=menu ;;
        --all)          MODE=direct ;;
        --only)         MODE=direct; INSTALLER_ARGS+=(--only "${2:?--only needs a list}"); shift ;;
        --only=*)       MODE=direct; INSTALLER_ARGS+=(--only "${1#*=}") ;;
        --no-download)  MODE=direct; INSTALLER_ARGS+=(--no-download) ;;
        --download-only) MODE=none ;;
        --update)       MODE=update ;;
        --check)        MODE=check ;;
        -h|--help)      sed -n '3,23p' "$0" 2>/dev/null || true; exit 0 ;;
        *) fail "Unknown option: $1" ;;
    esac
    shift
done

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Token goes to curl through a config file so it never appears in 'ps' output.
AUTH=()
if [[ -n "$TOKEN" ]]; then
    printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" > "$TMP/auth.conf"
    chmod 600 "$TMP/auth.conf"
    AUTH=(-K "$TMP/auth.conf")
fi
refused() {   # explain a 401/403/404 from GitHub
    if [[ -z "$TOKEN" ]]; then
        fail "GitHub refused the request. The repo is private: set GH_TOKEN to a read-only token first (see README)."
    fi
    fail "GitHub refused the request. Check that the token is valid, not expired, and has read access to $REPO."
}

# ------------------------------------------- check for a newer add-on version --
if [[ "$MODE" == check ]]; then
    if ! LATEST="$(curl -fsS --retry 2 --connect-timeout 20 "${AUTH[@]}" -H "Accept: application/vnd.github.sha" \
                   "${SWITCH2_COMMITS_URL:-https://api.github.com/repos/$REPO/commits/$BRANCH}" 2>"$TMP/curl.err")"; then
        grep -qE '404|401|403' "$TMP/curl.err" && refused
        fail "Could not reach GitHub: $(tr -d '\r' < "$TMP/curl.err" | tail -n 1)"
    fi
    LATEST="$(printf '%s' "$LATEST" | tr -cd '0-9a-f')"
    INSTALLED="$( { head -n 1 "$VERSION_FILE" 2>/dev/null || true; } | tr -cd '0-9a-f')"
    printf 'installed=%s\nlatest=%s\n' "${INSTALLED:-unknown}" "${LATEST:-unknown}"
    [[ -n "$LATEST" ]] || fail "GitHub returned no version."
    # The installed version is the short commit ID from the package folder's name
    # (7 characters or more); GitHub answers with the full one.
    if [[ ${#INSTALLED} -ge 7 && "$LATEST" == "$INSTALLED"* ]]; then exit 0; fi
    exit 10
fi

# --------------------------------------------------- download the package --
URL="${SWITCH2_TARBALL:-https://api.github.com/repos/$REPO/tarball/$BRANCH}"
say "Downloading $REPO ($BRANCH)..."
CURL=(curl -fL --retry 3 --connect-timeout 20 -o "$TMP/pkg.tar.gz")
[[ "$URL" == https://api.github.com/* ]] && CURL+=("${AUTH[@]}")
if ! "${CURL[@]}" "$URL" 2>"$TMP/curl.err"; then
    grep -qE '404|401|403' "$TMP/curl.err" && refused
    fail "Download failed: $(tr -d '\r' < "$TMP/curl.err" | tail -n 1)"
fi

mkdir -p "$TMP/x"
tar -xzf "$TMP/pkg.tar.gz" -C "$TMP/x" || fail "The download is not a valid package archive."
SRC="$(find "$TMP/x" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
[[ -f "$SRC/Install-Eglantine-Batocera-Compatibility.sh" ]] || fail "Downloaded package is incomplete."
# GitHub names the archive folder <owner>-<repo>-<commit>; that commit is
# the add-on version. The installer records it for "Update this add-on".
SHA="${SRC##*-}"
printf '%s\n%s\n' "$SHA" "$(date '+%Y-%m-%d %H:%M')" > "$SRC/.addon-version"

# --download-only and --menu keep the package (.keep marks that it was asked
# for, so updates refresh it). Otherwise it is installed from the temporary
# folder; the installer removes the copy earlier versions left in /userdata.
if [[ "$MODE" == none || "$MODE" == menu || -f "$TARGET/.keep" ]]; then
    touch "$SRC/.keep"
    # Swapped in only after the download fully succeeded.
    rm -rf "$TARGET.new"
    mkdir -p "$(dirname "$TARGET")"
    cp -a "$SRC" "$TARGET.new"
    rm -rf "$TARGET"
    mv "$TARGET.new" "$TARGET"
    chmod +x "$TARGET"/*.sh 2>/dev/null || true
    say "Package saved to $TARGET"
    SRC="$TARGET"
fi

# ------------------------------------------------- run by the BUA or SBUA app --
# Those apps put their own killall first in PATH. An add-on installed from one is
# updated and uninstalled there: "managed-by" names it, and Switch 2 Manager then
# leaves both to it. Installing with the command from the README takes it back.
IN_APP=0
MANAGED_BY="$USERDATA/system/add-ons/Switch2/managed-by"
case "$(type -P killall || true)" in */bua_bin.*) IN_APP=1 ;; esac
app_name() {   # by the launcher that started it: SBUA.sh or BUA.sh
    local pid=$PPID line
    while [[ "$pid" =~ ^[0-9]+$ ]] && (( pid > 1 )); do
        line="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null || true)"
        case "$line" in
            *SBUA*|*KevoBato/sbua*) echo SBUA; return ;;
            */BUA.sh*|*batocera-unofficial-addons/main/app*|*BatoceraUnofficialAddOns*) echo BUA; return ;;
        esac
        pid="$(sed -n 's/^PPid:[[:space:]]*//p' "/proc/$pid/status" 2>/dev/null || true)"
    done
    [[ -s "$MANAGED_BY" ]] && head -n 1 "$MANAGED_BY" || echo "BUA or SBUA"
}
have_emulators() { compgen -G "$USERDATA/system/add-ons/Switch2/*.AppImage" >/dev/null; }

# The apps update an add-on by running its installer again. With emulators already
# here that updates those, instead of downloading every one that is missing.
APP_UPDATE=0
if (( IN_APP )) && [[ "$MODE" == direct && ${#INSTALLER_ARGS[@]} -eq 0 ]] && have_emulators; then
    APP_UPDATE=1
    INSTALLER_ARGS=(--no-download)
fi

update_emulators() {
    local dest="$USERDATA/system/add-ons/Switch2" new answer=no
    new="$(python3 "$dest/switch2.py" new-builds 2>/dev/null || true)"
    if [[ -n "$new" ]] && command -v dialog >/dev/null; then
        dialog --title "New emulators" --yesno "This update can also download emulators that are new to the add-on:\n\n$new\n\nAbout 120 MB each. Download them? (No: the next update asks again.)" 14 72 && answer=yes
    fi
    SWITCH2_UI=window SWITCH2_EMULATORS_ONLY=1 SWITCH2_NEW_BUILDS="$answer" \
        bash "$dest/Update-Switch2.sh" | grep -v '^@@' || true
}

# ------------------------------------------------------------------ install --
finish() {   # finish <installer's exit code> [message]
    local rc="$1"
    if [[ "$rc" != 0 && "$MODE" == direct && " ${INSTALLER_ARGS[*]} " != *" --no-download "* ]] \
       && ! have_emulators; then
        say "The add-on is installed, but no emulator could be downloaded (see above). Check the"
        say "internet connection, then run this again."
        exit 1
    fi
    # 2 = installed, and the check found something still to do, such as keys on a
    # new install. That isn't a failed install, and add-on apps would show it as one.
    if (( rc == 2 )); then
        say "Installed. The check above lists what is still to do (keys and firmware on a new install)."
        say "Restart EmulationStation (or reboot), then open Switch 2 Manager from F1."
        rc=0
    fi
    # In the BUA and SBUA apps this only asks them to restart EmulationStation when they close.
    if (( rc == 0 && IN_APP )); then killall -9 emulationstation || true; fi
    exit "$rc"
}
case "$MODE" in
    none)
        say "Done. Install it with: bash $TARGET/Install-Eglantine-Batocera-Compatibility.sh" ;;
    direct)
        bash "$SRC/Install-Eglantine-Batocera-Compatibility.sh" "${INSTALLER_ARGS[@]}" && rc=0 || rc=$?
        if [[ -d "$USERDATA/system/add-ons/Switch2" ]]; then
            if (( IN_APP )); then app="$(app_name)"; echo "$app" > "$MANAGED_BY"; else rm -f "$MANAGED_BY"; fi
        fi
        if (( APP_UPDATE )) && [[ $rc -eq 0 || $rc -eq 2 ]]; then update_emulators; fi
        if (( rc == 0 )); then
            say "Done. Restart EmulationStation (or reboot), then open Switch 2 Manager from F1"
            say "for artwork, settings and checking this computer."
        fi
        finish "$rc" ;;
    update)
        # Scripts, menus and configs only; downloaded emulators and settings stay.
        bash "$SRC/Install-Eglantine-Batocera-Compatibility.sh" --no-download && rc=0 || rc=$?
        say "Add-on updated to version ${SHA:0:7}."
        finish "$rc" ;;
    menu)
        # When piped from curl, stdin is the script itself, so the menu reads
        # from the terminal instead.
        if [[ -r /dev/tty ]] && { : </dev/tty; } 2>/dev/null; then
            bash "$TARGET/Install-Eglantine-GUI.sh" </dev/tty
        else
            say "No terminal available for the menu; installing all builds."
            bash "$TARGET/Install-Eglantine-Batocera-Compatibility.sh"
        fi ;;
esac
