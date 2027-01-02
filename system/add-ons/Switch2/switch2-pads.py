#!/usr/bin/env python3
# Switch 2 for Batocera: the controllers set up in Batocera, written into the emulator's qt-config.ini.
# SPDX-License-Identifier: GPL-2.0-or-later
"""Usage: switch2-pads.py <game>     (SWITCH2_PLAYERS: the controllers EmulationStation gave, as JSON)
       switch2-pads.py --own      the emulator's own setup is used: give it its Joy-Con driver back

Each player's controller is looked up in EmulationStation's controller settings (es_input.cfg) and written as
the emulator's own [Controls] keys, by EmulationStation's button numbers, as Batocera does for its emulators.
EmulationStation names the face buttons by their place on a Nintendo pad (A right, B bottom), so they go to the
same Switch buttons. Batocera's hotkey becomes Home when it is a button of its own.

Two Joy-Cons joined in Batocera (press L and R on them together) are one controller, "Nintendo Switch Combined
Joy-Cons". Batocera still lists the two halves beside it, so those are left out here. The emulators also have a Joy-Con
driver of their own, on by default, which takes the Joy-Cons away from Batocera; it is off with this setup.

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
# The wireless Switch 2 controllers (switch2gc.py). The GameCube one's setup in Batocera is for GameCube games, where l2
# and r2 are the big L and R; here those are L and R, the small ZL (pageup) is ZL, and Z (pagedown) is ZR.
GAMECUBE = "050000007e0500007320000001000000"
PRO2 = "050000007e0500006920000001000000"
# the Capture button of those two, which EmulationStation has no name for
CAPTURE = {GAMECUBE: 12, PRO2: 16}
GAMECUBE_BUTTONS = BUTTONS | {"l2": "button_l", "pageup": "button_zl", "r2": "button_r", "pagedown": "button_zr"}
HAT = {1: "up", 2: "right", 4: "down", 8: "left"}
TYPES = {"0": "Pro Controller", "1": "Dual Joy-Cons"}


COMBINED = "Nintendo Switch Combined Joy-Cons"
# newer Linux versions call the halves by the first name, older ones by the second
LEFT, RIGHT = ("Joy-Con (L)", "Nintendo Switch Left Joy-Con"), ("Joy-Con (R)", "Nintendo Switch Right Joy-Con")
DRIVER = "enable_joycon_driver"


def without_halves(players):
    """The players without the two halves of each joined pair; a Joy-Con used alone stays a player. The joined pair
    takes the place of its first half."""
    players = list(players)
    names = [player.get("name", "") for player in players]
    for _ in range(names.count(COMBINED)):
        halves = [next(index for index, name in enumerate(names) if name in side)
                  for side in (LEFT, RIGHT) if any(name in side for name in names)]
        pair = names.index(COMBINED)
        place = min([pair, *halves])
        joined = players[pair]
        names[pair] = "joined"
        for index in sorted(halves, reverse=True):
            del players[index], names[index]
        old = names.index("joined")
        del players[old], names[old]
        players.insert(place, joined)
        names.insert(place, "done")
    return players


def driver_mark():
    """Says that the emulator's own Joy-Con driver was turned off here, and not by the person."""
    return settings.QT_CONFIG + ".joycon-driver-off"


def own_setup():
    if os.path.isfile(driver_mark()):
        ini = settings.QtIni(settings.QT_CONFIG)
        ini.set(SECTION, DRIVER, "true", "true")
        ini.save()
        os.remove(driver_mark())
        print("[pads] the emulator's own Joy-Con driver is on again")
    return 0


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
    for name, target in (GAMECUBE_BUTTONS if guid == GAMECUBE else BUTTONS).items():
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
    """CONTROLLER TYPE from batocera.conf: the game's, else the system's; "" when it isn't set."""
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
    value = found.get("game") or found.get("system") or ""
    return value if value in TYPES else ""


def main():
    game = sys.argv[1] if len(sys.argv) > 1 else ""
    if game == "--own":
        return own_setup()
    try:
        players = json.loads(os.environ.get("SWITCH2_PLAYERS") or "[]")
    except ValueError:
        players = []
    configs = input_configs()
    kind = controller_type(game)
    written, seen = [], {}
    for player in without_halves(players)[:MAX_PLAYERS]:
        guid, name = player.get("guid", ""), player.get("name", "")
        config = find_config(configs, name, guid)
        if not guid or config is None:
            print(f"[pads] {name or 'a controller'}: not set up in Batocera, skipped")
            continue
        # the emulator numbers controllers of the same kind from 0
        port = seen.get(guid, 0)
        seen[guid] = port + 1
        keys = lines_for(config, guid, port)
        if name == COMBINED:
            # joycond's buttons 4 and 11, which EmulationStation has no name for
            keys.setdefault("button_screenshot", f"engine:sdl,port:{port},guid:{guid},button:4")
            keys.setdefault("button_home", f"engine:sdl,port:{port},guid:{guid},button:11")
        if guid in CAPTURE:
            keys.setdefault("button_screenshot", f"engine:sdl,port:{port},guid:{guid},button:{CAPTURE[guid]}")
        written.append((name, keys))
    if not written:
        print("[pads] no controller from EmulationStation; the emulator's own setup stays")
        return 3
    ini = settings.QtIni(settings.QT_CONFIG)
    for number in range(MAX_PLAYERS):
        prefix = f"player_{number}_"
        if number < len(written):
            name, keys = written[number]
            # Pro Controller unless chosen; a joined pair is what the console calls Dual Joy-Cons
            shown = kind or ("1" if name == COMBINED else "0")
            ini.set(SECTION, prefix + "connected", "true", "false")
            ini.set(SECTION, prefix + "type", shown, "false")
            for key, value in keys.items():
                ini.set(SECTION, prefix + key, f'"{value}"', "false")
            print(f"[pads] player {number + 1}: {name} as {TYPES[shown]} ({len(keys)} controls)")
        elif number:
            ini.set(SECTION, prefix + "connected", "false", "false")
    if (ini.get(SECTION, DRIVER) or ["true"])[0] != "false":
        ini.set(SECTION, DRIVER, "false", "false")
        with open(driver_mark(), "w", encoding="utf-8"):
            pass
    ini.save()
    return 0


if __name__ == "__main__":
    sys.exit(main())
