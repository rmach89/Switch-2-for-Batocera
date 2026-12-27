#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Apply the Switch 2 settings chosen in EmulationStation (per game or for
the whole system) to Eglantine's qt-config.ini before a game starts.

A setting left on its default in ES gets back the emulator's own value, the
one set in Eglantine's window, so ES choices for one game don't leak into
the next. If that value is changed in Eglantine's window in the meantime,
the new value is kept.

Usage: eglantine-settings.py <game folder>   (no game: only restore)
"""
import json
import os
import re
import sys

BATOCERA_CONF = os.environ.get("BATOCERA_CONF", "/userdata/system/batocera.conf")
# The build's own config (Launch.sh passes it: each emulator now keeps its own folder).
QT_CONFIG = os.environ.get("EGLANTINE_QT_CONFIG", "/userdata/system/.config/eden/qt-config.ini")
# One state file per config file.
STATE_FILE = os.path.join(os.environ.get("EGLANTINE_ADDON_DIR", "/userdata/system/add-ons/Switch2"),
                          os.environ.get("SWITCH2_SETTINGS_STATE", "settings-state.json"))
SYSTEM = "switch2"

# ES option -> qt-config.ini (section, key). ES choice values are the
# emulator's own values (enum numbers or true/false), written unchanged.
OPTIONS = {
    "eglantine_console_mode": ("System", "use_docked_mode"),
    "eglantine_memory_layout": ("Core", "memory_layout_mode"),
    "eglantine_language": ("System", "language_index"),
    "eglantine_region": ("System", "region_index"),
    "eglantine_backend": ("Renderer", "backend"),
    "eglantine_resolution": ("Renderer", "resolution_setup"),
    "eglantine_vsync": ("Renderer", "use_vsync"),
    "eglantine_scaling_filter": ("Renderer", "scaling_filter"),
    "eglantine_fsr_sharpness": ("Renderer", "fsr_sharpening_slider"),
    "eglantine_anti_aliasing": ("Renderer", "anti_aliasing"),
    "eglantine_aspect_ratio": ("Renderer", "aspect_ratio"),
    "eglantine_frame_gen": ("Renderer", "frame_gen"),
    "eglantine_frame_gen_type": ("Renderer", "frame_gen_type"),
    "eglantine_frame_gen_multiplier": ("Renderer", "frame_gen_multiplier"),
    "eglantine_gpu_accuracy": ("Renderer", "gpu_accuracy"),
    "eglantine_dma_accuracy": ("Renderer", "dma_accuracy"),
    "eglantine_async_shaders": ("Renderer", "use_asynchronous_shaders"),
    "eglantine_disk_shader_cache": ("Renderer", "use_disk_shader_cache"),
    "eglantine_anisotropy": ("Renderer", "max_anisotropy"),
    "eglantine_astc_decode": ("Renderer", "accelerate_astc"),
    "eglantine_astc_recompression": ("Renderer", "astc_recompression"),
    "eglantine_vram_usage": ("Renderer", "vram_usage_mode"),
    "eglantine_nvdec": ("Renderer", "nvdec_emulation"),
    "eglantine_frame_pacing": ("Renderer", "frame_pacing_mode"),
    "eglantine_dyna_state": ("Renderer", "dyna_state"),
    "eglantine_cpu_accuracy": ("Cpu", "cpu_accuracy"),
    "eglantine_multicore": ("Core", "use_multi_core"),
    "eglantine_use_speed_limit": ("Core", "use_speed_limit"),
    "eglantine_speed_limit": ("Core", "speed_limit"),
    # Lichii only (other builds ignore the key)
    "eglantine_oot_aa": ("Renderer", "oot_anti_aliasing"),
    # The computer's mouse as the Switch's USB mouse (every build)
    "eglantine_usb_mouse": ("Controls", "mouse_enabled"),
    # Lichii: the computer's mouse drives the Joy-Con 2 mouse whenever a game turns it on; these choose which
    # Joy-Con it is (true: left) and the mouse button held for both-hands mode (0 back, 1 forward, 2 right)
    "eglantine_joycon2_mouse_left": ("Controls", "joycon2_mouse_left"),
    "eglantine_joycon2_both_hands": ("Controls", "joycon2_mouse_both_hands_button"),
}
# Updates and DLC from the games folder: added to the emulator's external content folders (scanned for .nsp, .nsz,
# .xci and .xcz, subfolders too), so they work without installing them. On unless ES sets it off.
EXTERNAL_OPTION = "eglantine_external_content"
USERDATA = os.environ.get("USERDATA", "/userdata")
# Holds updates/ and dlc/; the emulators look in its folders too
CONTENT_FOLDER = os.environ.get("SWITCH2_CONTENT", os.path.join(USERDATA, "updates_dlc/switch2-content"))
# Where they were at first; switch2.py moves the files over, and this is only kept while some are left in it
OLD_CONTENT_FOLDER = os.path.join(USERDATA, "switch2-content")
# Earlier versions used the games folder; it is only kept while update or DLC files are still in it
GAMES_FOLDER = os.environ.get("SWITCH2_ROMS", os.path.join(USERDATA, "roms/switch2"))
EXTERNAL_KEY = "Paths\\external_content_dirs"

# ES options that set several emulator keys at once: option -> {ES value: {(section, key): value}}.
# Each key is restored on its own when the option goes back to default.
_MKW = ("mkw_60fps", "mkw_30fps", "mkw_dynamic_fps")
_HYRULE = ("hyrule_dynamic_fps", "hyrule_30fps")
COMPOSITE = {
    # Mario Kart World's frame rate (60 FPS is Lichii's; 30 FPS and Dynamic are in Eglantine too)
    "eglantine_mkw_fps": {
        mode: {("Renderer", key): "true" if key == on else "false" for key in _MKW}
        for mode, on in (("60", "mkw_60fps"), ("30", "mkw_30fps"), ("dynamic", "mkw_dynamic_fps"),
                         ("off", None))},
    # Hyrule Warriors: Age of Imprisonment: 30 FPS while 60 can't be held, or always
    "eglantine_hyrule_fps": {
        mode: {("Renderer", key): "true" if key == on else "false" for key in _HYRULE}
        for mode, on in (("dynamic", "hyrule_dynamic_fps"), ("30", "hyrule_30fps"), ("off", None))},
}


def entries():
    """(state name, section, key) for every emulator key the ES options can set."""
    found = [(option, section, key) for option, (section, key) in OPTIONS.items()]
    for option, modes in COMPOSITE.items():
        keys = sorted({place for values in modes.values() for place in values})
        found += [(f"{option}:{key}", section, key) for section, key in keys]
    return found


def wanted_values(chosen):
    """{state name: value} for what ES asks for."""
    values = {option: value for option, value in chosen.items() if option in OPTIONS}
    for option, modes in COMPOSITE.items():
        for (section, key), value in modes.get(chosen.get(option, ""), {}).items():
            values[f"{option}:{key}"] = value
    return values


def es_settings(game):
    """The eglantine_* options from batocera.conf: the game's own, else the
    system's."""
    name = os.path.basename(game.rstrip("/"))
    system, per_game = {}, {}
    game_line = re.compile(r'^' + SYSTEM + r'\["(.*)"\]\.(eglantine_\w+)=(.*)$')
    system_line = re.compile(r'^' + SYSTEM + r'\.(eglantine_\w+)=(.*)$')
    try:
        with open(BATOCERA_CONF, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                m = game_line.match(line)
                if m:
                    if name and m.group(1) == name:
                        per_game[m.group(2)] = m.group(3)
                    continue
                m = system_line.match(line)
                if m:
                    system[m.group(1)] = m.group(2)
    except OSError:
        pass
    merged = {**system, **per_game}
    return {k: v.strip() for k, v in merged.items()
            if (k in OPTIONS or k in COMPOSITE or k == EXTERNAL_OPTION) and v.strip() not in ("", "auto", "default")}


class QtIni:
    """Line-based editing of qt-config.ini that keeps everything else as is.
    Each setting is two lines: key\\default=true|false and key=value."""

    def __init__(self, path):
        self.path = path
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                self.lines = f.read().splitlines()
        except OSError:
            self.lines = []

    def _section(self, section):
        """(index of the header, index after the section's last line)"""
        start = None
        for i, line in enumerate(self.lines):
            if line.strip() == f"[{section}]":
                start = i
            elif start is not None and line.startswith("["):
                return start, i
        return (start, len(self.lines)) if start is not None else (None, None)

    def _find(self, section, key):
        start, end = self._section(section)
        if start is None:
            return None
        for i in range(start + 1, end):
            if self.lines[i].startswith(key + "="):
                return i
        return None

    def get(self, section, key):
        """(value, default flag) or None when the key is not there."""
        i = self._find(section, key)
        if i is None:
            return None
        value = self.lines[i].split("=", 1)[1]
        j = self._find(section, key + "\\default")
        default = self.lines[j].split("=", 1)[1] if j is not None else None
        return [value, default]

    def set(self, section, key, value, default):
        start, end = self._section(section)
        if start is None:
            self.lines += ["", f"[{section}]"]
            start, end = len(self.lines) - 1, len(self.lines)
        for name, val in ((key + "\\default", default), (key, value)):
            if val is None:
                continue
            i = self._find(section, name)
            if i is None:
                self.lines.insert(start + 1, f"{name}={val}")
            else:
                self.lines[i] = f"{name}={val}"

    def remove(self, section, key):
        for name in (key, key + "\\default"):
            i = self._find(section, name)
            if i is not None:
                del self.lines[i]

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")
        os.replace(tmp, self.path)


def external_folders(ini):
    """The emulator's external content folders, in order."""
    start, end = ini._section("UI")
    if start is None:
        return []
    found = {}
    pattern = re.compile(r"^" + re.escape(EXTERNAL_KEY) + r"\\(\d+)\\path=(.*)$")
    for line in ini.lines[start + 1:end]:
        m = pattern.match(line)
        if m:
            found[int(m.group(1))] = m.group(2).strip().strip('"')
    return [found[i] for i in sorted(found) if found[i]]


def set_external_folders(ini, folders):
    start, end = ini._section("UI")
    if start is None:
        ini.lines += ["", "[UI]"]
        start, end = len(ini.lines) - 1, len(ini.lines)
    keep = [line for line in ini.lines[start + 1:end] if not line.startswith(EXTERNAL_KEY + "\\")]
    lines = [f"{EXTERNAL_KEY}\\{i}\\path={folder}" for i, folder in enumerate(folders, 1)]
    lines.append(f"{EXTERNAL_KEY}\\size={len(folders)}")
    ini.lines[start + 1:end] = lines + keep


def games_folder_has_content():
    try:
        sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
        import switch2
        switch2.make_content_folders()
        return bool(switch2.misplaced_content())
    except Exception:  # noqa: BLE001 - keep what worked before when this can't tell
        return True


def apply_external_content(ini, on):
    """Adds or removes the updates and DLC folder; other folders set in the emulator's window stay. True if
    changed."""
    folders = external_folders(ini)
    ours = []
    if on:
        ours = [CONTENT_FOLDER]
        if games_folder_has_content():
            ours.append(GAMES_FOLDER)
            print(f"[eglantine] update or DLC files are still in {GAMES_FOLDER}: Switch 2 Manager > Settings > "
                  f"Updates and DLC moves them to {CONTENT_FOLDER}")
        if CONTENT_FOLDER != OLD_CONTENT_FOLDER and os.path.isdir(OLD_CONTENT_FOLDER):
            ours.append(OLD_CONTENT_FOLDER)
            print(f"[eglantine] some files could not be moved out of {OLD_CONTENT_FOLDER}; it is still read")
    wanted = [f for f in folders
              if f.rstrip("/") not in (CONTENT_FOLDER, OLD_CONTENT_FOLDER, GAMES_FOLDER)] + ours
    if sorted(wanted) == sorted(folders):
        return False
    set_external_folders(ini, wanted)
    print(f"[eglantine] updates and DLC from {CONTENT_FOLDER}: {'on' if on else 'off'}")
    return True


def main():
    game = sys.argv[1] if len(sys.argv) > 1 else ""
    chosen = es_settings(game) if game else {}
    wanted = wanted_values(chosen)
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}

    ini = QtIni(QT_CONFIG)
    changed = False
    for option, section, key in entries():
        cur = ini.get(section, key)
        cur_value = cur[0] if cur else None
        saved = state.get(option)
        value = wanted.get(option)
        if value is not None:
            # Remember the emulator's own value, unless this is still the value
            # written for an earlier game
            base = cur if saved is None or cur_value != saved["written"] else saved["base"]
            if cur_value != value or (cur and cur[1] != "false"):
                ini.set(section, key, value, "false")
                changed = True
            state[option] = {"base": base, "written": value}
            print(f"[eglantine] {section}/{key}={value} (from EmulationStation)")
        elif saved is not None:
            # Back to the emulator's own value, unless it was changed in
            # Eglantine's window since
            if cur_value == saved["written"]:
                if saved["base"] is None:
                    ini.remove(section, key)
                else:
                    ini.set(section, key, saved["base"][0], saved["base"][1])
                changed = True
            del state[option]

    if game and apply_external_content(ini, chosen.get(EXTERNAL_OPTION, "on") != "off"):
        changed = True
    if changed:
        ini.save()
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, STATE_FILE)


if __name__ == "__main__":
    main()
