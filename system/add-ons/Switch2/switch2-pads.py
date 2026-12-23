#!/usr/bin/env python3
# Switch 2 for Batocera: the controllers set up in Batocera, written into the emulator's qt-config.ini.
# SPDX-License-Identifier: GPL-2.0-or-later
"""Usage: switch2-pads.py <game>     (SWITCH2_PLAYERS: the controllers EmulationStation gave, as JSON)

Each player's controller is looked up in EmulationStation's controller settings (es_input.cfg) and written as
the emulator's own [Controls] keys, by EmulationStation's button numbers, as Batocera does for its emulators.
EmulationStation names the face buttons by their place on a Nintendo pad (A right, B bottom), so they go to the
same Switch buttons. Batocera's hotkey becomes Home when it is a button of its own.

Exit codes: 0 controllers written, 3 no controller to set up (the emulator's own setup stays), 1 error."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.realpath(__file__))
SPEC = importlib.util.spec_from_file_location("eglantine_settings", os.path.join(HERE, "eglantine-settings.py"))
settings = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(settings)

USERDATA = os.environ.get("USERDATA", "/userdata")
INPUT_FILES = [os.environ.get("SWITCH2_ES_INPUT", ""), "/tmp/es_input_players.cfg",
               f"{USERDATA}/system/configs/emulationstation/es_input.cfg", "/usr/share/emulationstation/es_input.cfg"]
SECTION = "Controls"
MAX_PLAYERS = 8
# EmulationStation's name -> the emulator's button
BUTTONS = {"a": "button_a", "b": "button_b", "x": "button_x", "y": "button_y",
           "pageup": "button_l", "pagedown": "button_r", "l2": "button_zl", "r2": "button_zr",
           "l3": "button_lstick", "r3": "button_rstick", "start": "button_plus", "select": "button_minus",
           "up": "button_dup", "down": "button_ddown", "left": "button_dleft", "right": "button_dright",
           "hotkey": "button_home"}
STICKS = {"lstick": ("joystick1left", "joystick1up"), "rstick": ("joystick2left", "joystick2up")}
HAT = {1: "up", 2: "right", 4: "down", 8: "left"}
TYPES = {"0": "Pro Controller", "1": "Dual Joy-Cons"}


def input_configs():
    found = []
    for path in INPUT_FILES:
        if path and os.path.isfile(path):
            try:
                found += ET.parse(path).getroot().findall("inputConfig")
            except ET.ParseError:
                pass
    return found


def find_config(configs, name, guid):
    for test in (lambda c: c.get("deviceGUID") == guid and c.get("deviceName") == name,
                 lambda c: c.get("deviceGUID") == guid, lambda c: c.get("deviceName") == name):
        for config in configs:
            if config.get("type") == "joystick" and test(config):
                return config
    return None


def lines_for(config, guid, port):
    """{emulator key: value} for one controller."""
    base = f"engine:sdl,port:{port},guid:{guid}"
    inputs = {item.get("name"): item for item in config.findall("input")}
    keys = {}
    select = inputs.get("select")
    for name, target in BUTTONS.items():
        item = inputs.get(name)
        if item is None:
            continue
        kind, number = item.get("type"), item.get("id")
        value = int(item.get("value") or 0)
        if name == "hotkey" and (kind != "button" or (select is not None and select.get("type") == "button"
                                                     and select.get("id") == number)):
            continue  # the hotkey is Select (Minus) on most pads: no Home button then
        if kind == "button":
            keys[target] = f"{base},button:{number}"
        elif kind == "hat" and value in HAT:
            keys[target] = f"{base},hat:{number},direction:{HAT[value]}"
        elif kind == "axis":
            sign = "+" if value > 0 else "-"
            keys[target] = f"{base},axis:{number},threshold:{'0.500000' if value > 0 else '-0.500000'},invert:{sign}"
    for target, (across, up) in STICKS.items():
        x, y = inputs.get(across), inputs.get(up)
        if x is not None and y is not None and x.get("type") == y.get("type") == "axis":
            # EmulationStation notes the value it saw for left and up: -1 on an ordinary stick
            invert_x = "+" if int(x.get("value") or -1) < 0 else "-"
            invert_y = "+" if int(y.get("value") or -1) < 0 else "-"
            keys[target] = (f"{base},axis_x:{x.get('id')},axis_y:{y.get('id')},deadzone:0.150000,range:1.000000,"
                            f"invert_x:{invert_x},invert_y:{invert_y}")
    return keys


def controller_type(game):
    """CONTROLLER TYPE from batocera.conf: the game's, else the system's; Pro Controller by default."""
    name = os.path.basename(game.rstrip("/"))
    found = {}
    try:
        with open(settings.BATOCERA_CONF, encoding="utf-8", errors="replace") as file:
            for line in file:
                match = re.match(r'^switch2(?:\["(.*)"\])?\.switch2_controller_type=(.*)$', line.strip())
                if match and (match.group(1) is None or match.group(1) == name):
                    found["game" if match.group(1) is not None else "system"] = match.group(2).strip()
    except OSError:
        pass
    value = found.get("game") or found.get("system") or "0"
    return value if value in TYPES else "0"


def main():
    game = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        players = json.loads(os.environ.get("SWITCH2_PLAYERS") or "[]")
    except ValueError:
        players = []
    configs = input_configs()
    kind = controller_type(game)
    written, seen = [], {}
    for player in players[:MAX_PLAYERS]:
        guid, name = player.get("guid", ""), player.get("name", "")
        config = find_config(configs, name, guid)
        if not guid or config is None:
            print(f"[pads] {name or 'a controller'}: not set up in Batocera, skipped")
            continue
        # the emulator numbers controllers of the same kind from 0
        port = seen.get(guid, 0)
        seen[guid] = port + 1
        written.append((name, lines_for(config, guid, port)))
    if not written:
        print("[pads] no controller from EmulationStation; the emulator's own setup stays")
        return 3
    ini = settings.QtIni(settings.QT_CONFIG)
    for number in range(MAX_PLAYERS):
        prefix = f"player_{number}_"
        if number < len(written):
            name, keys = written[number]
            ini.set(SECTION, prefix + "connected", "true", "false")
            ini.set(SECTION, prefix + "type", kind, "false")
            for key, value in keys.items():
                ini.set(SECTION, prefix + key, f'"{value}"', "false")
            print(f"[pads] player {number + 1}: {name} as a {TYPES[kind]} ({len(keys)} controls)")
        elif number:
            ini.set(SECTION, prefix + "connected", "false", "false")
    ini.save()
    return 0


if __name__ == "__main__":
    sys.exit(main())
