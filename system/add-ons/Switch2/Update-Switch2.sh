#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later

# Builds by their names in menus: "eden_nx2 hortensia_pgo" -> "Eden NX2, Hortensia PGO"
pretty_builds() {
    local out="$1" pair
    for pair in hortensia_standard:"Hortensia" hortensia_pgo:"Hortensia PGO" orchid_standard:"Orchid" \
                orchid_pgo:"Orchid PGO" lichii_standard:"Lichii" lichii_pgo:"Lichii PGO" eden_nx2:"Eden NX2" \
                pokedinner:"PokeDinner" fritchii:"Fritchii" standard:"Eglantine" pgo:"Eglantine PGO"; do
        # whole words only (eden_nx2.AppImage counts), longest names first
        out="$(sed -E "s/(^|[^a-z_])${pair%%:*}(\.AppImage)?([^a-z_]|$)/\1${pair#*:}\3/g; s/(^|[^a-z_])${pair%%:*}(\.AppImage)?([^a-z_]|$)/\1${pair#*:}\3/g" <<<"$out")"
    done
    printf '%s\n' "$out"
}
# Switch 2 Update: updates the add-on itself from GitHub, then every
# emulator build that is installed. Run from F1 > Applications > Switch 2
# Manager > Update everything, or:  bash /userdata/system/add-ons/Switch2/Update-Switch2.sh
#
# With SWITCH2_UI=window (Switch 2 Manager) nothing is asked: the steps and
# the summary are printed, and what would have been asked comes back as a
# line the window acts on (@@token-needed@@, @@token-refused@@). The window
# passes a token in SWITCH2_TOKEN, and SWITCH2_REMEMBER=1 to keep it.
#
# While the GitHub repo is public, no token is needed. If it is private,
# updating the add-on needs a read-only token: you are asked for it, and can
# choose to remember it on this machine (stored in the add-on folder,
# readable only by Batocera's root user, deleted on uninstall). Emulator
# updates never need a token.
set -u

main() {
    local USERDATA="${USERDATA:-/userdata}"
    local DEST="$USERDATA/system/add-ons/Switch2"
    local INSTALL_SH="$DEST/install.sh"
    local UPDATER="$DEST/Switch2-Updater.py"
    local TOKEN_FILE="$DEST/.github-token"
    local LOG="$DEST/update.log"
    local TITLE="Switch 2 Update"

    local UI=text
    if [[ "${SWITCH2_UI:-}" == window ]]; then UI=window
    elif command -v dialog >/dev/null 2>&1; then UI=dialog
    elif command -v whiptail >/dev/null 2>&1; then UI=whiptail; fi

    msg() {
        if [[ $UI == window ]]; then printf '@@summary@@\n%b\n' "$1"
        elif [[ $UI == text ]]; then printf '\n%b\n\n' "$1"; read -r -p "Press Enter to close..." _ || true
        else $UI --title "$TITLE" --msgbox "$1" 16 72; fi
    }
    yesno() {   # in the window: only remembering a token, when it was asked for there
        if [[ $UI == window ]]; then [[ "$1" == Remember* && "${SWITCH2_REMEMBER:-0}" == 1 ]]
        elif [[ $UI == text ]]; then local a; read -r -p "$(printf '%b' "$1") [y/N] " a; [[ "$a" == [yY]* ]]
        else $UI --title "$TITLE" --yesno "$1" 14 72; fi
    }
    ask_token() {   # prints the token, or nothing if skipped
        if [[ $UI == window ]]; then
            [[ -n "${SWITCH2_TOKEN:-}" ]] && printf '%s' "$SWITCH2_TOKEN" || echo "@@token-needed@@" >&2
        elif [[ $UI == text ]]; then
            local t; printf '%b\n' "$1" >&2; read -rs -p "Token (Enter to skip): " t >&2 || true; echo >&2; printf '%s' "$t"
        else
            $UI --title "$TITLE" --passwordbox "$1" 14 72 3>&1 1>&2 2>&3 || true
        fi
    }

    [[ -d "$DEST" ]] || { msg "The Switch 2 add-on is not installed."; return 1; }
    [[ $UI == window ]] || clear 2>/dev/null || true
    : > "$LOG"
    local summary=""

    # ------------------------------------------------------ 1. the add-on --
    if [[ "${SWITCH2_EMULATORS_ONLY:-0}" == 1 ]]; then
        :   # install.sh, run by the BUA or SBUA app, has just updated the add-on
    elif [[ ! -f "$INSTALL_SH" ]]; then
        summary+="Add-on: can't update from here (it was installed from a zip).\nInstall once with the curl command from the README to enable this.\n\n"
    else
        local TOKEN="" remembered=0 new_token=0 no_token_ok=0
        if [[ -s "$TOKEN_FILE" ]]; then
            TOKEN="$(tr -d '[:space:]' < "$TOKEN_FILE")"; remembered=1
        else
            # A public repo needs no token: try without one first, and only
            # ask if GitHub refuses (the repo is private).
            local probe
            probe="$(GH_TOKEN="" GITHUB_TOKEN="" bash "$INSTALL_SH" --check 2>&1)"
            if printf '%s' "$probe" | grep -q 'refused'; then
                TOKEN="$(ask_token "The add-on's GitHub repo is private.\n\nPaste your read-only GitHub token (starts with github_pat_), or leave it empty to update only the emulators.")"
                TOKEN="$(printf '%s' "$TOKEN" | tr -d '[:space:]')"
                [[ -n "$TOKEN" ]] && new_token=1
            else
                no_token_ok=1
            fi
        fi

        if [[ -z "$TOKEN" ]] && (( ! no_token_ok )); then
            summary+="Add-on: skipped (no token).\n\n"
        else
            echo "[Switch2 Update] Checking for a newer add-on version..."
            local out rc
            out="$(GH_TOKEN="$TOKEN" bash "$INSTALL_SH" --check 2>&1)"; rc=$?
            printf '%s\n' "$out" >> "$LOG"
            local installed latest
            installed="$(printf '%s\n' "$out" | sed -n 's/^installed=//p')"
            latest="$(printf '%s\n' "$out" | sed -n 's/^latest=//p')"
            # Another add-on replaced or removed the Switch 2 system: install again to put it back.
            if (( rc == 0 )); then
                if ! grep -qs 'switch2-launch.py' "$USERDATA/system/configs/emulationstation/es_systems_switch2.cfg" \
                   || python3 "$DEST/switch2.py" sbua check 2>/dev/null; then
                    echo "[Switch2 Update] The Switch 2 system was changed by another add-on; putting it back..."
                    rc=10
                fi
            fi
            case $rc in
                0)  summary+="Add-on: up to date (version ${latest:0:7}).\n\n" ;;
                10) echo "[Switch2 Update] Updating the add-on ${installed:0:7} -> ${latest:0:7}..."
                    if GH_TOKEN="$TOKEN" bash "$INSTALL_SH" --update 2>&1 | tee -a "$LOG"; [[ ${PIPESTATUS[0]} -eq 0 || ${PIPESTATUS[0]} -eq 2 ]]; then
                        summary+="Add-on: updated to version ${latest:0:7}.\n\n"
                    else
                        summary+="Add-on: update failed (see $LOG).\n\n"
                    fi ;;
                *)  summary+="Add-on: $(printf '%s\n' "$out" | grep 'ERROR' | tail -n 1 | sed 's/.*ERROR: //')\n\n"
                    if (( remembered )) && printf '%s' "$out" | grep -q 'refused'; then
                        [[ $UI == window ]] && echo "@@token-refused@@"
                        yesno "GitHub refused the saved token (expired or removed?).\n\nForget it so you're asked for a new one next time?" && rm -f "$TOKEN_FILE"
                    fi
                    new_token=0 ;;
            esac
            if (( new_token )) && [[ $rc -eq 0 || $rc -eq 10 ]]; then
                if yesno "Remember this token on this Batocera, so you aren't asked next time?\n\nIt's stored in the add-on folder, readable only by Batocera's root user, and deleted on uninstall."; then
                    (umask 077; printf '%s\n' "$TOKEN" > "$TOKEN_FILE"); chmod 600 "$TOKEN_FILE"
                fi
            fi
        fi
        TOKEN=""
    fi

    # --------------------------------------------------- 2. the emulators --
    # Re-read the paths: the add-on update may have installed a newer updater.
    local builds=() f k
    for f in "$DEST"/*.AppImage; do
        [[ -f "$f" ]] || continue
        k="$(basename "$f" .AppImage)"
        case "$k" in
            eglantine_standard) k=standard ;;
            eglantine_pgo) k=pgo ;;
            eglantine_pokedinner) k=pokedinner ;;
        esac
        builds+=("$k")
    done
    # Emulators that are new to the add-on come with the update once (listed in
    # offered-builds afterwards), so a build deleted later doesn't come back. It
    # says so first: Switch 2 Manager asks before it starts (SWITCH2_NEW_BUILDS),
    # the terminal asks here. "Not now" asks again next time. Keep NEW_BUILDS in
    # step with switch2.py.
    local NEW_BUILDS=(eden_nx2 hortensia_pgo) OFFERED="$DEST/offered-builds" added=()
    declare -A NAME=([eden_nx2]="Eden NX2" [hortensia_standard]="Hortensia" [hortensia_pgo]="Hortensia PGO")
    if (( ${#builds[@]} > 0 )); then
        for k in "${NEW_BUILDS[@]}"; do
            grep -qx "$k" "$OFFERED" 2>/dev/null && continue
            [[ " ${builds[*]} " == *" $k "* ]] && continue
            added+=("$k")
        done
    fi
    if (( ${#added[@]} )); then
        local list="" answer="${SWITCH2_NEW_BUILDS:-}"
        for k in "${added[@]}"; do list+="  - ${NAME[$k]}\n"; done
        if [[ -z "$answer" ]]; then
            if [[ $UI == window ]]; then answer=no
            elif yesno "New emulators\n\nThis update can also download emulators that are new to the add-on:\n\n${list}\nAbout 120 MB each. Download them now? (No: the next update asks again.)"; then answer=yes
            else answer=no; fi
        fi
        if [[ "$answer" == yes ]]; then
            builds+=("${added[@]}")
            echo "[Switch2 Update] New emulators to download: ${added[*]}"
        else
            echo "[Switch2 Update] New emulators not downloaded this time: ${added[*]}"
            summary+="New emulators not downloaded: $(for k in "${added[@]}"; do printf '%s, ' "${NAME[$k]}"; done | sed 's/, $//') (the next update asks again).\n\n"
        fi
    fi
    if (( ${#builds[@]} == 0 )); then
        # none yet (an install with --no-download, or all deleted): download every build, as an install would
        builds=(standard pgo pokedinner lichii_standard lichii_pgo orchid_standard orchid_pgo fritchii eden_nx2 hortensia_pgo)
        echo "[Switch2 Update] No emulators installed yet: downloading them"
    fi
    if (( ${#builds[@]} == 0 )); then
        summary+="Emulators: none installed."
    elif ! command -v python3 >/dev/null 2>&1 || [[ ! -f "$UPDATER" ]]; then
        summary+="Emulators: can't update (Python 3 or the updater is missing)."
    else
        echo "[Switch2 Update] Checking emulator builds: ${builds[*]}"
        local eout
        eout="$(python3 "$UPDATER" --update --only "$(IFS=,; echo "${builds[*]}")" 2>&1 | tee -a "$LOG")"
        # builds that were asked for but have no download for this computer (yet)
        local missing
        missing="$(grep -o '[a-z0-9_]*: not available yet' <<<"$eout" | sed 's/: not available yet//' | sort -u | paste -sd, - | sed 's/,/, /g')"
        if [[ -n "$missing" ]]; then
            summary+="Not available to download (no Linux file in their latest release): $(pretty_builds "$missing").\n\n"
        fi
        if grep -q 'Installed/updated:' <<<"$eout"; then
            summary+="Emulators: $(pretty_builds "$(grep 'Installed/updated:' <<<"$eout" | tail -n 1 | sed 's/.*Installed\/updated: //')")"
        elif grep -q 'ERROR' <<<"$eout"; then
            summary+="Emulators: some checks failed (see $LOG)."
        else
            summary+="Emulators: all up to date."
        fi
        # each build's icon for the build lists, taken from its (new) AppImage now so F1 opens without waiting
        python3 "$DEST/switch2.py" build-icons "${builds[@]}" >/dev/null 2>&1 || true
        # remember every new build that is here now (a failed download is tried again next time)
        for k in "${NEW_BUILDS[@]}"; do
            [[ -f "$DEST/$k.AppImage" ]] && ! grep -qx "$k" "$OFFERED" 2>/dev/null && echo "$k" >> "$OFFERED"
        done
    fi

    msg "$summary\n\nFull log: $LOG"
    return 0
}

# Everything runs inside main(), which bash reads in full first, so the
# add-on update can safely replace this file while it runs.
main "$@"
exit $?
