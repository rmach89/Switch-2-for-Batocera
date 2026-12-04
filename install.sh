#!/bin/bash
# Switch 2 for Batocera - one-line installer.
#
# Private repo (needs a read-only GitHub token, see README):
#   read -rs GH_TOKEN && export GH_TOKEN
#   curl -fsSL -H "Authorization: Bearer $GH_TOKEN" -H "Accept: application/vnd.github.raw" \
#     https://api.github.com/repos/rmach89/Switch-2-for-Batocera/contents/install.sh | bash
#
# Options go after "bash -s --", for example:
#   ... | bash -s -- --only pgo,lichii_pgo     install without menus
#   ... | bash -s -- --all                     install all builds without menus
#   ... | bash -s -- --no-download             scripts only, no emulators
# With no options it opens the setup menu (needs a terminal).
#
# The token is only used for these downloads. It is never written to disk
# or shown in output.
set -euo pipefail

REPO="${SWITCH2_REPO:-rmach89/Switch-2-for-Batocera}"
BRANCH="${SWITCH2_BRANCH:-main}"
TARGET="${SWITCH2_TARGET:-/userdata/Switch-2-for-Batocera}"
TOKEN="${GH_TOKEN:-${GITHUB_TOKEN:-}}"

say()  { printf '[Switch2 install] %s\n' "$*"; }
fail() { printf '[Switch2 install] ERROR: %s\n' "$*" >&2; exit 1; }

[[ -d /userdata/system || -n "${SWITCH2_TARGET:-}" ]] || fail "Run this on Batocera (no /userdata/system found)."
command -v curl >/dev/null 2>&1 || fail "curl is not available."
command -v tar  >/dev/null 2>&1 || fail "tar is not available."

INSTALLER_ARGS=()
MODE=menu
while (( $# )); do
    case "$1" in
        --all)          MODE=direct ;;
        --only)         MODE=direct; INSTALLER_ARGS+=(--only "${2:?--only needs a list}"); shift ;;
        --only=*)       MODE=direct; INSTALLER_ARGS+=(--only "${1#*=}") ;;
        --no-download)  MODE=direct; INSTALLER_ARGS+=(--no-download) ;;
        --download-only) MODE=none ;;
        -h|--help)      sed -n '2,19p' "$0" 2>/dev/null || true; exit 0 ;;
        *) fail "Unknown option: $1" ;;
    esac
    shift
done

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# --------------------------------------------------- download the package --
URL="${SWITCH2_TARBALL:-https://api.github.com/repos/$REPO/tarball/$BRANCH}"
say "Downloading $REPO ($BRANCH)..."
CURL=(curl -fL --retry 3 --connect-timeout 20 -o "$TMP/pkg.tar.gz")
if [[ -n "$TOKEN" && "$URL" == https://api.github.com/* ]]; then
    # Passed through a header file so the token never appears in 'ps' output.
    printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" > "$TMP/auth.conf"
    chmod 600 "$TMP/auth.conf"
    CURL+=(-K "$TMP/auth.conf")
fi
if ! "${CURL[@]}" "$URL" 2>"$TMP/curl.err"; then
    if grep -qE '404|401|403' "$TMP/curl.err"; then
        if [[ -z "$TOKEN" ]]; then
            fail "GitHub refused the download. The repo is private: set GH_TOKEN to a read-only token first (see README)."
        fi
        fail "GitHub refused the download. Check that the token is valid, not expired, and has read access to $REPO."
    fi
    fail "Download failed: $(tr -d '\r' < "$TMP/curl.err" | tail -n 1)"
fi

mkdir -p "$TMP/x"
tar -xzf "$TMP/pkg.tar.gz" -C "$TMP/x" || fail "The download is not a valid package archive."
SRC="$(find "$TMP/x" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
[[ -f "$SRC/Install-Eglantine-Batocera-Compatibility.sh" ]] || fail "Downloaded package is incomplete."

# Keep a copy for the setup menu (updates, default build, verification).
# Swapped in only after the download fully succeeded.
rm -rf "$TARGET.new"
mkdir -p "$(dirname "$TARGET")"
cp -a "$SRC" "$TARGET.new"
rm -rf "$TARGET"
mv "$TARGET.new" "$TARGET"
chmod +x "$TARGET"/*.sh 2>/dev/null || true
say "Package saved to $TARGET"

# ------------------------------------------------------------------ install --
case "$MODE" in
    none)
        say "Done. Run the setup menu any time with: bash $TARGET/Install-Eglantine-GUI.sh" ;;
    direct)
        bash "$TARGET/Install-Eglantine-Batocera-Compatibility.sh" "${INSTALLER_ARGS[@]}" ;;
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
