#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Read-only check of the Switch 2 setup. Changes nothing, launches nothing.
# Exit status: 0 = no failures, 1 = at least one [FAIL].
set -u
USERDATA="${USERDATA:-/userdata}"
ADDON="$USERDATA/system/add-ons/Switch2"
UPDATE_WITH="Switch 2 Manager > Update everything"
[[ -s "$ADDON/managed-by" ]] && UPDATE_WITH="an update in $(head -n 1 "$ADDON/managed-by")"
ROM_DIR="$USERDATA/roms/switch2"
ES_CFG="$USERDATA/system/configs/emulationstation"
BATOCERA_CONF="$USERDATA/system/batocera.conf"
PASS=0; WARN=0; FAIL=0
ok()   { printf '[PASS] %s\n' "$*"; PASS=$((PASS+1)); }
warn() { printf '[WARN] %s\n' "$*"; WARN=$((WARN+1)); }
fail() { printf '[FAIL] %s\n' "$*"; FAIL=$((FAIL+1)); }
hdr()  { printf '\n--- %s ---\n' "$*"; }

printf '=== Switch 2 setup check (read-only) ===\n'

hdr "System"
v="$(head -n 1 /usr/share/batocera/batocera.version 2>/dev/null)"
[[ -n "$v" ]] && ok "Batocera $v" || warn "Batocera version not detected"
arch="$(uname -m)"
case "$arch" in
  x86_64|aarch64) ok "CPU architecture: $arch" ;;
  *) fail "CPU architecture $arch: no Eglantine/Lichii builds exist for it" ;;
esac

GLIBC="$(getconf GNU_LIBC_VERSION 2>/dev/null | grep -oE '[0-9]+\.[0-9]+' | head -n 1)"
[[ -z "$GLIBC" ]] && command -v python3 >/dev/null 2>&1 && \
  GLIBC="$(python3 -c 'import os;print(os.confstr("CS_GNU_LIBC_VERSION").split()[-1])' 2>/dev/null)"
if [[ -z "$GLIBC" ]]; then
  warn "Could not detect glibc version (AppImages need 2.39+)"
elif [[ "$(printf '%s\n' 2.39 "$GLIBC" | sort -V | head -n 1)" == 2.39 ]]; then
  ok "glibc $GLIBC (Eglantine and Lichii AppImages need 2.39+)"
else
  fail "glibc $GLIBC is older than 2.39: Eglantine and Lichii AppImages will not start on this Batocera version"
fi

if command -v python3 >/dev/null 2>&1; then ok "Python 3: $(python3 -V 2>&1)"
else warn "Python 3 missing: updater and ES per-game settings cannot run"; fi
command -v yad >/dev/null 2>&1 && ok "yad (Switch 2 Manager windows): found" \
  || warn "yad missing: Switch 2 Manager cannot open its windows"
if command -v python3 >/dev/null 2>&1; then
  python3 -c 'import PIL' 2>/dev/null && ok "Pillow (artwork previews and combined pictures): found" \
    || warn "Pillow missing: no artwork previews or combined pictures"
fi
if command -v batocera-launch >/dev/null 2>&1; then ok "Batocera's launcher: batocera-launch (exit hotkey, controllers, power and video options)"
elif command -v emulatorlauncher >/dev/null 2>&1; then ok "Batocera's launcher: emulatorlauncher (exit hotkey, controllers, power and video options)"
else warn "Batocera's launcher not found: games start directly, with the add-on's own exit hotkey and options"; fi
grep -q 'switch2-launch.py' "$USERDATA/system/configs/emulationstation/es_systems_switch2.cfg" 2>/dev/null \
  || warn "es_systems_switch2.cfg is from an older version (re-run Install / repair, then restart EmulationStation)"
# every emulator folder there is (Eglantine and Lichii moved off Eden's "eden" folder)
for fam in eden eglantine lichii orchid pokedinner fritchii eden-nx2 hortensia; do
  l="$USERDATA/system/.local/share/$fam/nand/user/save"
  shared=eden; [[ "$fam" == fritchii ]] && shared=fritchii
  if [[ -L "$l" && "$(readlink -f "$l")" == "$(readlink -f "$USERDATA/saves/switch2/$shared" 2>/dev/null)" ]]; then ok "Saves ($fam): $USERDATA/saves/switch2/$shared"
  elif [[ -L "$l" ]]; then ok "Saves ($fam): your own link to $(readlink "$l")"
  elif [[ -d "$l" ]]; then warn "Saves ($fam) are still in the emulator's folder (moved to /userdata/saves/switch2 at the next game start)"; fi
done
n="$(ls -d "$ADDON"/mix/*/template.xml 2>/dev/null | wc -l)"
(( n > 0 )) && ok "Combined picture templates: $n" || warn "No combined picture templates in $ADDON/mix"

mem_kb="$(awk '/MemTotal/{print $2}' /proc/meminfo 2>/dev/null)"
if [[ -n "$mem_kb" ]]; then
  mem_gb=$(( (mem_kb + 524288) / 1048576 ))
  (( mem_gb >= 16 )) && ok "RAM: ${mem_gb} GB" || warn "RAM: ${mem_gb} GB (16 GB recommended for Switch 2 games)"
fi

if [[ -e /dev/fuse ]]; then ok "FUSE available (AppImages mount directly)"
else warn "No /dev/fuse: launcher will use extract-and-run mode (slower start)"; fi

if ls /dev/dri/renderD* >/dev/null 2>&1; then ok "GPU render node present"
else fail "No /dev/dri render node: no usable GPU driver"; fi
if command -v vulkaninfo >/dev/null 2>&1; then
  gpu="$(vulkaninfo --summary 2>/dev/null | awk -F'= ' '/deviceName/{print $2; exit}')"
  [[ -n "$gpu" ]] && ok "Vulkan device: $gpu" || warn "vulkaninfo found no Vulkan device (OpenGL fallback only)"
else
  warn "vulkaninfo not available; Vulkan support not checked"
fi

free_mb="$(df -Pm "$USERDATA" 2>/dev/null | awk 'NR==2{print $4}')"
[[ -n "$free_mb" ]] && { (( free_mb >= 2048 )) && ok "Free space on userdata: $((free_mb/1024)) GB" \
  || warn "Only ${free_mb} MB free on userdata (updates need room for a second copy)"; }

hdr "Add-on files"
for f in Launch.sh Switch2-Updater.py Update-Switch2.sh eglantine-settings.py Eglantine-Compatibility-Check.sh updater.conf \
         switch2-manager switch2.py scraper.py mix.py pad.py switch2-launch.py switch2-pads.py power.py switch2_themes.py \
         launcher/switch2_batocera.py launcher/generators/switch2/switch2Generator.py; do
  [[ -f "$ADDON/$f" ]] && ok "$f" || fail "Missing: $ADDON/$f"
done
[[ -x "$ADDON/Launch.sh" ]] || warn "Launch.sh not executable (ES runs it through bash, so this is OK)"
for f in es_systems_switch2.cfg es_features_switch2.cfg; do
  [[ -f "$ES_CFG/$f" ]] && ok "ES config: $f" || fail "Missing ES config: $ES_CFG/$f"
done

SERVICE="$USERDATA/system/services/switch2"
[[ -x "$SERVICE" ]] && ok "Boot service installed: $SERVICE" || warn "Boot service missing: $SERVICE (re-run Install / repair)"
APPS_SYS="${APPS_SYS:-/usr/share/applications}"
LOGO_DEST="${LOGO_DEST:-/usr/share/emulationstation/themes/es-theme-carbon/art/logos/switch2.png}"
n=0; for l in "$APPS_SYS"/switch2-*.desktop; do [[ -L "$l" && -e "$l" ]] && n=$((n+1)); done
(( n > 0 )) && ok "F1 shortcut links in $APPS_SYS: $n" || warn "No F1 shortcut links in $APPS_SYS yet (the service creates them at boot)"
st="$(USERDATA="$USERDATA" APPS_SYS="$APPS_SYS" LOGO_DEST="$LOGO_DEST" THEME_ROOTS="${THEME_ROOTS:-}" bash "$SERVICE" status 2>/dev/null)"
case "$st" in
  *"theme logo links: 0"*|"") warn "Switch 2 logo not linked into any theme (cosmetic; the service links it at boot)" ;;
  *) lg="$(sed -n 's/.*theme logo links: \([0-9]*\).*/\1/p' <<<"$st")"
     bg="$(sed -n 's/.*theme background links: \([0-9]*\).*/\1/p' <<<"$st")"
     th="$(sed -n 's/.*(\(.*\))$/\1/p' <<<"$st")"
     ok "Switch 2 logo in ${lg:-0} theme folder(s), background in ${bg:-0}${th:+ ($th)}" ;;
esac
for f in eglantine lichii manager; do
  [[ -f "$USERDATA/system/.local/share/applications/switch2-$f.desktop" ]] \
    && ok "F1 shortcut: switch2-$f" || warn "F1 shortcut missing: switch2-$f (re-run Install / repair)"
done

hdr "Emulator builds"
selected="$(awk 'index($0,"switch2.core=")==1{v=substr($0,14)} END{print v}' "$BATOCERA_CONF" 2>/dev/null)"
[[ -z "$selected" ]] && selected="$(awk 'index($0,"switch2.eglantine_build=")==1{v=substr($0,25)} END{print v}' "$BATOCERA_CONF" 2>/dev/null)"
[[ -z "$selected" ]] && selected="$(tr -d '[:space:]' < "$ADDON/selected-emulator" 2>/dev/null)"
selected="${selected:-standard}"
declare -A FILES=([standard]=eglantine_standard [pgo]=eglantine_pgo [pokedinner]=eglantine_pokedinner \
                  [lichii_standard]=lichii_standard [lichii_pgo]=lichii_pgo \
                  [orchid_standard]=orchid_standard [orchid_pgo]=orchid_pgo [fritchii]=fritchii \
                  [eden_nx2]=eden_nx2 [hortensia_standard]=hortensia_standard [hortensia_pgo]=hortensia_pgo)
any=0
INSTALLED=()
for kind in standard pgo pokedinner lichii_standard lichii_pgo orchid_standard orchid_pgo fritchii \
            eden_nx2 hortensia_standard hortensia_pgo; do
  app="$ADDON/${FILES[$kind]}.AppImage"
  tag=""
  command -v python3 >/dev/null 2>&1 && [[ -f "$ADDON/update-info.json" ]] && \
    tag="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("builds",{}).get(sys.argv[2],{}).get("tag",""))' "$ADDON/update-info.json" "$kind" 2>/dev/null)"
  mark=""; [[ "$kind" == "$selected" ]] && mark=" [default]"
  if [[ -f "$app" ]]; then
    any=1; INSTALLED+=("$kind")
    head -c 4 "$app" | grep -q 'ELF' && ok "$kind${tag:+ ($tag)}$mark" \
      || fail "$kind: $app is not a valid AppImage (corrupt download?)"
  elif [[ -n "$mark" ]]; then
    fail "$kind is the default build but is not installed"
  else
    warn "$kind not installed (optional)"
  fi
done
(( any )) || fail "No emulator build installed. Use $UPDATE_WITH to download them."

hdr "Keys, firmware, games"
# Each emulator keeps its own keys and firmware, in the folder it uses: one check per folder.
declare -A SEEN=()
for kind in "${INSTALLED[@]}"; do
  fam=eden
  command -v python3 >/dev/null 2>&1 && fam="$(python3 "$ADDON/switch2.py" data-folder "$kind" 2>/dev/null || echo eden)"
  [[ -n "${SEEN[$fam]:-}" ]] && continue
  SEEN[$fam]=1
  data="$USERDATA/system/.local/share/$fam"
  if ls "$data"/keys/prod.keys >/dev/null 2>&1; then ok "$fam: prod.keys present"
  else warn "$fam: no prod.keys in $data/keys (its games will not start without keys from your console; set them up in that emulator's window, F1 > Eglantine or Lichii)"; fi
  if [[ -d "$data/nand/system/Contents/registered" ]] && \
     find "$data/nand/system/Contents/registered" -mindepth 1 -print -quit 2>/dev/null | grep -q .; then
    ok "$fam: firmware installed"
  else
    warn "$fam: no firmware found (install it from that emulator's window)"
  fi
  if [[ "$fam" == eden ]]; then
    case "$kind" in standard|pgo|lichii_standard|lichii_pgo)
      warn "$kind still uses Eden's folder: newer builds move to their own and ask once to import it (choose Import)" ;;
    esac
  fi
done
if [[ -d "$ROM_DIR" ]]; then
  n="$(find "$ROM_DIR" -mindepth 1 -maxdepth 1 \( -iname '*.sw2' -o -iname '*.nsp' -o -iname '*.xci' -o -iname '*.nup' -o -iname '*.nx' \) 2>/dev/null | wc -l)"
  (( n > 0 )) && ok "$n game(s) in $ROM_DIR" || warn "No games in $ROM_DIR yet"
  while IFS= read -r d; do
    find "$d" -type f -path '*/exefs/main' -print -quit | grep -q . || warn "$(basename "$d"): no exefs/main inside; it will not launch"
  done < <(find "$ROM_DIR" -mindepth 1 -maxdepth 1 -type d -iname '*.sw2' 2>/dev/null)
else
  warn "ROM folder $ROM_DIR does not exist"
fi
python3 "$ADDON/switch2.py" sbua check 2>/dev/null \
  && warn "SBUA's Switch 2 add-on is installed too and uses the same system: $UPDATE_WITH takes over from it"
CONTENT_DIR="${SWITCH2_CONTENT:-$USERDATA/updates_dlc/switch2-content}"
for kind in updates dlc; do
  n="$(find "$CONTENT_DIR/$kind" -type f \( -iname '*.nsp' -o -iname '*.nsz' -o -iname '*.xci' -o -iname '*.xcz' \) 2>/dev/null | wc -l)"
  ok "$n file(s) in $CONTENT_DIR/$kind"
done
n="$(USERDATA="$USERDATA" python3 "$ADDON/switch2.py" misplaced-content 2>/dev/null | grep -c .)"
(( n > 0 )) && warn "$n update/DLC file(s) still in the games folder: Switch 2 Manager > Settings > Updates and DLC moves them"

if [[ -f "$USERDATA/system/logs/switch2-launch.log" ]] && grep -q 'ERROR' "$USERDATA/system/logs/switch2-launch.log"; then
  hdr "Last launch"
  warn "Last launch reported: $(grep 'ERROR' "$USERDATA/system/logs/switch2-launch.log" | tail -n 1 | sed 's/^\[Switch2\] //')"
fi

hdr "Relay (artwork, ScreenScraper, logs)"
# the relay the add-on uses (ARTWORK_RELAY in switch2.conf overrides it)
RELAY="$(sed -n 's/^ARTWORK_RELAY=//p' "$ADDON/switch2.conf" 2>/dev/null | tail -n 1)"
RELAY="${RELAY:-https://ps5bato-log-relay.rmachnowski2000.workers.dev/}"; RELAY="${RELAY%/}"
ask_relay() {  # ask_relay <header value> <path>: prints the HTTP status, then the answer
  curl -s -m 25 -w '\n%{http_code}' -H "X-Switch2-Batocera: $1" "$RELAY$2" 2>/dev/null
}
if ! command -v curl >/dev/null 2>&1; then
  warn "curl missing: the relay can't be checked"
else
  out="$(ask_relay artwork-1 /switch2/artwork/list)"; code="${out##*$'\n'}"; body="${out%$'\n'*}"
  if [[ "$code" == 000 ]]; then
    warn "Relay not reachable ($RELAY): no internet, or the address is wrong"
  elif [[ "$code" == 200 ]] && grep -q '"files"' <<<"$body"; then
    n="$(grep -o '"[^"]*/[^"]*\.\(png\|jpg\|jpeg\|webp\|mp4\)"' <<<"$body" | wc -l)"
    ok "Switch 2 artwork collection: $n files"
  elif grep -q 'AnyPS5 converter' <<<"$body"; then
    warn "Relay runs older code without Switch 2 artwork: paste relay/worker.js from PS5 on Batocera again and deploy"
  else
    warn "Switch 2 artwork: the relay answered $code: $(head -c 200 <<<"$body") (check the token has Contents read-only on switch2artwork)"
  fi
  if [[ "$code" != 000 ]]; then
    out="$(ask_relay screenscraper-1 '/switch2/screenscraper/systemesListe.php?output=json')"
    code="${out##*$'\n'}"; body="${out%$'\n'*}"
    if [[ "$code" == 200 ]] && grep -qi '"systemes"' <<<"$body"; then
      if grep -qiE '"(nom_[a-z]+|noms_commun)" *: *"[^"]*switch ?2' <<<"$body"; then
        ok "ScreenScraper through the relay: works, and it lists the Switch 2"
      else
        ok "ScreenScraper through the relay: works (it doesn't list the Switch 2 yet, so it is skipped for now)"
      fi
    elif [[ "$code" == 503 ]] && grep -q 'not set up' <<<"$body"; then
      warn "ScreenScraper through the relay: not set up (add the secrets SS_DEVID and SS_DEVPASSWORD to the worker)"
    elif [[ "$code" == 401 || "$code" == 403 ]] && ! grep -q 'only answers Switch 2' <<<"$body"; then
      warn "ScreenScraper refused the relay's developer login ($code): check SS_DEVID and SS_DEVPASSWORD"
    elif [[ "$code" == 430 || "$code" == 431 ]]; then
      warn "ScreenScraper: today's limit for the shared developer login is used up (a free account of your own raises it)"
    elif [[ "$code" == 404 || "$code" == 405 ]] && ! grep -q 'Not a ScreenScraper page' <<<"$body"; then
      warn "Relay runs older code without ScreenScraper: paste relay/worker.js from PS5 on Batocera again and deploy"
    else
      warn "ScreenScraper through the relay answered $code: $(head -c 200 <<<"$body")"
    fi
  fi
  if [[ "$code" != 000 ]]; then
    # the add-on's keys for IGDB, TheGamesDB and RAWG: each site's console list, through the relay
    for site in igdb thegamesdb rawg; do
      case $site in
        igdb) out="$(curl -s -m 25 -w '\n%{http_code}' -H 'X-Switch2-Batocera: igdb-1' -H 'Content-Type: text/plain' \
                 --data 'fields id, name; search "switch 2"; limit 20;' "$RELAY/switch2/igdb/platforms" 2>/dev/null)" ;;
        thegamesdb) out="$(ask_relay thegamesdb-1 /switch2/thegamesdb/Platforms)" ;;
        rawg) out="$(ask_relay rawg-1 '/switch2/rawg/platforms?page_size=40')" ;;
      esac
      c="${out##*$'\n'}"; b="${out%$'\n'*}"
      if [[ "$c" == 200 ]]; then
        grep -qi 'switch 2' <<<"$b" && ok "$site through the relay: works, and it lists the Switch 2" \
          || ok "$site through the relay: works (it may not list the Switch 2 on this page yet)"
      elif [[ "$c" == 503 ]]; then warn "$site through the relay: not set up (its key is missing on the worker)"
      elif [[ "$c" == 404 || "$c" == 405 ]] && ! grep -q 'page the add-on uses' <<<"$b"; then
        warn "$site through the relay: the relay runs older code (paste relay/worker.js again and deploy)"
      else warn "$site through the relay answered $c: $(head -c 160 <<<"$b")"; fi
    done
  fi
  printf 'Sending logs is not tried here (it would open an issue); use Send a log to the developer to test it.\n'
fi

printf '\nSummary: %d passed, %d warning(s), %d failure(s)\n' "$PASS" "$WARN" "$FAIL"
printf 'This checks files and prerequisites only; it cannot guarantee a given game will run.\n'
(( FAIL == 0 ))
