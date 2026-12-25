#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Switch 2 setup menu for Batocera (Eglantine / Lichii).
# Uses dialog or whiptail when present, otherwise a plain text menu.
# Run from the extracted package folder:  bash Install-Eglantine-GUI.sh
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"
INSTALLER="$ROOT/Install-Eglantine-Batocera-Compatibility.sh"
ADDON="/userdata/system/add-ons/Switch2"
UPDATER="$ADDON/Switch2-Updater.py"
CHECKER="$ADDON/Eglantine-Compatibility-Check.sh"
CONF="/userdata/system/batocera.conf"
LOG="$ADDON/setup-menu.log"
LAUNCH_LOG="/userdata/system/logs/switch2-launch.log"
TITLE="Switch 2 Setup (Eglantine / Lichii)"

BUILDS=(standard pgo pokedinner lichii_standard lichii_pgo orchid_standard orchid_pgo fritchii
        eden_nx2 hortensia_standard hortensia_pgo)
declare -A LABEL=([standard]="Eglantine Standard" [pgo]="Eglantine PGO" [pokedinner]="Eglantine PokeDinner"
                  [lichii_standard]="Lichii Standard" [lichii_pgo]="Lichii PGO"
                  [orchid_standard]="Orchid" [orchid_pgo]="Orchid PGO" [fritchii]="Fritchii"
                  [eden_nx2]="Eden NX2" [hortensia_standard]="Hortensia" [hortensia_pgo]="Hortensia PGO")
declare -A FILE=([standard]=eglantine_standard [pgo]=eglantine_pgo [pokedinner]=eglantine_pokedinner
                 [lichii_standard]=lichii_standard [lichii_pgo]=lichii_pgo
                 [orchid_standard]=orchid_standard [orchid_pgo]=orchid_pgo [fritchii]=fritchii
                 [eden_nx2]=eden_nx2 [hortensia_standard]=hortensia_standard [hortensia_pgo]=hortensia_pgo)

if command -v dialog >/dev/null 2>&1; then UI=dialog
elif command -v whiptail >/dev/null 2>&1; then UI=whiptail
else UI=text; fi

pause() { read -r -p "Press Enter to continue..." _ || true; }

ui_msg() {   # ui_msg <text>
    case $UI in
        text) printf '\n%b\n' "$1"; pause ;;
        *) $UI --title "$TITLE" --msgbox "$1" 14 74 ;;
    esac
}
ui_yesno() {
    case $UI in
        text) local a; read -r -p "$(printf '%b' "$1") [y/N] " a; [[ "$a" == [yY]* ]] ;;
        *) $UI --title "$TITLE" --yesno "$1" 14 74 ;;
    esac
}
ui_file() {  # ui_file <title> <path>
    [[ -f "$2" ]] || { ui_msg "Nothing to show yet:\n$2"; return; }
    case $UI in
        text) cat "$2"; pause ;;
        *) $UI --title "$1" --textbox "$2" 24 90 ;;
    esac
}
ui_menu() {  # ui_menu <prompt> <tag> <item> ...  -> prints chosen tag
    local prompt="$1"; shift
    if [[ $UI == text ]]; then
        local i=1 tags=()
        printf '\n== %s ==\n%s\n' "$TITLE" "$prompt" >&2
        while (( $# )); do printf '  %d) %s\n' "$i" "$2" >&2; tags+=("$1"); shift 2; i=$((i+1)); done
        local c; read -r -p "Choose [1-${#tags[@]}]: " c || return 1
        [[ "$c" =~ ^[0-9]+$ ]] && (( c >= 1 && c <= ${#tags[@]} )) || return 1
        printf '%s' "${tags[$((c-1))]}"
    else
        $UI --title "$TITLE" --menu "$prompt" 22 74 12 "$@" 3>&1 1>&2 2>&3
    fi
}
run_logged() {  # run a command with live output, keep a copy in $LOG
    mkdir -p "$ADDON"
    clear 2>/dev/null || true
    "$@" 2>&1 | tee "$LOG"
    local s=${PIPESTATUS[0]}
    printf '\n(exit status %s, log saved to %s)\n' "$s" "$LOG"
    pause
    return "$s"
}
need_install() {
    [[ -f "$UPDATER" ]] && return 0
    ui_msg "The add-on is not installed yet. Choose 'Install / repair' first."
    return 1
}
current_default() {
    local v
    v="$(awk 'index($0,"switch2.core=")==1{v=substr($0,14)} END{print v}' "$CONF" 2>/dev/null)"
    [[ -z "$v" ]] && v="$(awk 'index($0,"switch2.eglantine_build=")==1{v=substr($0,25)} END{print v}' "$CONF" 2>/dev/null)"
    [[ -z "$v" ]] && v="$(tr -d '[:space:]' < "$ADDON/selected-emulator" 2>/dev/null)"
    printf '%s' "${v:-standard}"
}
set_default_build() {  # ES's own Emulator choice for the system, and the add-on's default
    local emulator=eglantine
    case "$1" in lichii_*|fritchii|hortensia_*) emulator=lichii ;; esac
    set_conf switch2.emulator "$emulator"
    set_conf switch2.core "$1"
    # the older Emulator build option would otherwise still win
    grep -q '^switch2\.eglantine_build=' "$CONF" 2>/dev/null && set_conf switch2.eglantine_build ""
    printf '%s\n' "$1" > "$ADDON/selected-emulator"
}
set_conf() {  # set_conf key value  (empty value removes)
    if command -v batocera-settings-set >/dev/null 2>&1; then
        batocera-settings-set "$1" "$2"
    else
        local tmp="$CONF.tmp.$$"
        grep -v -F "$1=" "$CONF" > "$tmp" 2>/dev/null || true
        [[ -n "$2" ]] && printf '%s=%s\n' "$1" "$2" >> "$tmp"
        mv "$tmp" "$CONF"
    fi
}

do_install() {
    ui_yesno "Install or repair the Switch 2 add-on?\n\nThis backs up your current scripts, installs the ES system and options, and downloads any missing emulator builds (several hundred MB).\n\nYour settings and installed builds are kept." || return
    local only=""
    if ui_yesno "Download ALL eight main builds?\n(Eglantine x3, Lichii x2, Orchid x2, Fritchii; Eden NX2 and Hortensia are under Update emulators)\n\nChoose No to download only Eglantine PGO and Lichii PGO (recommended for most PCs)."; then
        only=""
    else
        only="pgo,lichii_pgo"
    fi
    local status cur
    if [[ -n "$only" ]]; then run_logged bash "$INSTALLER" --only "$only"
    else run_logged bash "$INSTALLER"; fi
    status=$?
    cur="$(current_default)"
    if [[ ! -f "$ADDON/${FILE[$cur]:-x}.AppImage" && -f "$ADDON/eglantine_pgo.AppImage" ]]; then
        set_default_build pgo
    fi
    case $status in
        0) ui_msg "Done.\n\nRestart EmulationStation (Main menu > Quit > Restart EmulationStation) so the Nintendo Switch 2 system appears." ;;
        2) ui_msg "Installed, but the check found problems. Review the [FAIL] lines with 'Run verification'." ;;
        3) ui_msg "Installed, but this Batocera's glibc is older than 2.39, which Eglantine and Lichii AppImages need.\n\nA newer Batocera release is required. Nothing in the system was changed." ;;
        *) ui_msg "The installer reported an error. See the log:\n$LOG" ;;
    esac
}

do_update() {
    need_install || return
    local choice
    choice=$(ui_menu "Update which builds?" \
        installed "All builds that are installed" \
        check     "Only check for updates (change nothing)" \
        standard  "${LABEL[standard]}" pgo "${LABEL[pgo]}" pokedinner "${LABEL[pokedinner]}" \
        lichii_standard "${LABEL[lichii_standard]}" lichii_pgo "${LABEL[lichii_pgo]}" \
        orchid_standard "${LABEL[orchid_standard]}" orchid_pgo "${LABEL[orchid_pgo]}" \
        fritchii "${LABEL[fritchii]}" \
        eden_nx2 "${LABEL[eden_nx2]} (download or update)" \
        hortensia_standard "${LABEL[hortensia_standard]} (download or update)" \
        hortensia_pgo "${LABEL[hortensia_pgo]} (download or update)") || return
    case "$choice" in
        check) run_logged python3 "$UPDATER" --check ;;
        installed)
            local list=() k
            for k in "${BUILDS[@]}"; do [[ -f "$ADDON/${FILE[$k]}.AppImage" ]] && list+=("$k"); done
            (( ${#list[@]} )) || { ui_msg "No builds installed yet; use Install / repair."; return; }
            run_logged python3 "$UPDATER" --update --only "$(IFS=,; echo "${list[*]}")" ;;
        *) run_logged python3 "$UPDATER" --update --only "$choice" ;;
    esac
}

do_default() {
    need_install || return
    local cur args=() k mark choice
    cur="$(current_default)"
    for k in "${BUILDS[@]}"; do
        mark=""; [[ -f "$ADDON/${FILE[$k]}.AppImage" ]] || mark=" (not installed)"
        [[ "$k" == "$cur" ]] && mark="$mark  <- current"
        args+=("$k" "${LABEL[$k]}$mark")
    done
    choice=$(ui_menu "Default build for all Switch 2 games (a game's own ES setting still wins):" "${args[@]}") || return
    set_default_build "$choice"
    [[ -f "$ADDON/${FILE[$choice]}.AppImage" ]] \
        && ui_msg "Default build set to ${LABEL[$choice]}." \
        || ui_msg "Default set to ${LABEL[$choice]}, but it is not installed. Use 'Update emulators' to download it."
}

do_open_emulator() {
    need_install || return
    local cur app
    cur="$(current_default)"
    app="$ADDON/${FILE[$cur]:-eglantine_standard}.AppImage"
    [[ -x "$app" ]] || { ui_msg "${LABEL[$cur]:-$cur} is not installed."; return; }
    ui_msg "Opening ${LABEL[$cur]} in a window.\n\nUse it to install your keys and firmware (Tools / File menu), map controllers and set a hotkey to exit games. Close the window to return here.\n\nLichii and Eglantine share these settings."
    "$app" >/dev/null 2>&1
}

do_autoupdate() {
    need_install || return
    local f="$ADDON/updater.conf" cur
    cur="$(awk -F= '$1=="auto_update"{print $2}' "$f" 2>/dev/null | tr -d '[:space:]')"
    if [[ "$cur" == 1 ]]; then
        ui_yesno "Automatic update check at game start is ON.\n\nTurn it off?" || return
        sed -i 's/^auto_update=.*/auto_update=0/' "$f"
    else
        ui_yesno "Turn on a daily update check when a game starts?\n\nOnly the build being launched is checked, but a new version can delay that launch by a few minutes while it downloads." || return
        grep -q '^auto_update=' "$f" && sed -i 's/^auto_update=.*/auto_update=1/' "$f" || echo 'auto_update=1' >> "$f"
    fi
    ui_msg "auto_update is now $(awk -F= '$1=="auto_update"{print $2}' "$f")."
}

if [[ ! -d /userdata/system ]]; then
    echo "This must be run on Batocera (missing /userdata/system)."; pause; exit 1
fi
[[ -f "$INSTALLER" ]] || { echo "Missing $INSTALLER - run this from the extracted package folder."; pause; exit 1; }

while true; do
    VER="$(head -n 1 "$ADDON/addon-version" 2>/dev/null | cut -c1-7)"
    choice=$(ui_menu "Add-on version: ${VER:-unknown}. Choose an action:" \
        1 "Install / repair" \
        2 "Update everything (add-on and emulators)" \
        u "Update emulators only" \
        3 "Choose default emulator build" \
        4 "Open emulator window (keys, firmware, controllers)" \
        5 "Run verification" \
        6 "View last game launch log" \
        7 "Toggle auto-update at game start" \
        8 "Uninstall" \
        9 "Exit") || exit 0
    case "$choice" in
        1) do_install ;;
        2) if [[ -f "$ADDON/Update-Switch2.sh" ]]; then
               bash "$ADDON/Update-Switch2.sh"
               # The add-on update may have replaced this menu; reopen the new one.
               [[ -f "$ROOT/Install-Eglantine-GUI.sh" ]] && exec bash "$ROOT/Install-Eglantine-GUI.sh"
               [[ -f /userdata/Switch-2-for-Batocera/Install-Eglantine-GUI.sh ]] && exec bash /userdata/Switch-2-for-Batocera/Install-Eglantine-GUI.sh
           else
               need_install
           fi ;;
        u) do_update ;;
        3) do_default ;;
        4) do_open_emulator ;;
        5) need_install && { bash "$CHECKER" > "$LOG" 2>&1; ui_file "Verification" "$LOG"; } ;;
        6) ui_file "Last launch" "$LAUNCH_LOG" ;;
        7) do_autoupdate ;;
        8) if [[ -f "$ADDON/Uninstall-Switch2.sh" ]]; then
               # Run from a temp copy: uninstalling deletes this menu's folder too.
               cp "$ADDON/Uninstall-Switch2.sh" /tmp/switch2-uninstall.sh
               bash /tmp/switch2-uninstall.sh
               [[ -d "$ADDON" && -f "$UPDATER" ]] || exit 0
           else
               ui_msg "Nothing to uninstall."
           fi ;;
        *) exit 0 ;;
    esac
done
