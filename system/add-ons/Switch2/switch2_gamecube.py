#!/usr/bin/env python3
# Switch 2 for Batocera: Nintendo's GameCube controller for the Switch 2, wireless (experimental).
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pairing, button setup and turning off, around switch2gc.py, which is the helper that talks to the controller.

switch2gc.py is Omakasera's, unchanged, and both apps can be installed together: its docstring has the rules. Here that
means: only our own list (switch2.json) is written or deleted, only our own helper is started or stopped, and the button
setup is only added when there is none, and only removed when it is ours and no other app has a controller paired.

Usage: switch2_gamecube.py remove     turn it off (the uninstaller)"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import switch2  # noqa: E402
import switch2_profiles  # noqa: E402
import switch2gc  # noqa: E402

APP = "switch2"
LOG = switch2.LOGS / "switch2-gamecube.log"
SERVICE = switch2.USERDATA / "system/services/switch2"
ES_INPUT = switch2.ES_CONFIG / "es_input.cfg"
RUN = Path(os.environ.get("SWITCH2_RUN", "/var/run/switch2-game.json"))
# The same as Omakasera's but for "by". Laid out for GameCube games; switch2-pads.py swaps L/ZL and R/Z for Switch 2 games.
ENTRY = """<inputConfig type="joystick" deviceName="Nintendo GameCube Controller" deviceGUID="050000007e0500007320000001000000" by="switch2">
	<input name="a" type="button" id="0" value="1" code="304" />
	<input name="b" type="button" id="1" value="1" code="305" />
	<input name="x" type="button" id="3" value="1" code="307" />
	<input name="y" type="button" id="4" value="1" code="308" />
	<input name="select" type="button" id="2" value="1" code="306" />
	<input name="start" type="button" id="10" value="1" code="315" />
	<input name="hotkey" type="button" id="11" value="1" code="316" />
	<input name="pageup" type="button" id="5" value="1" code="310" />
	<input name="pagedown" type="button" id="6" value="1" code="311" />
	<input name="l2" type="axis" id="2" value="1" code="2" />
	<input name="r2" type="axis" id="5" value="1" code="5" />
	<input name="up" type="hat" id="0" value="1" />
	<input name="right" type="hat" id="0" value="2" />
	<input name="down" type="hat" id="0" value="4" />
	<input name="left" type="hat" id="0" value="8" />
	<input name="joystick1left" type="axis" id="0" value="-1" code="0" />
	<input name="joystick1up" type="axis" id="1" value="-1" code="1" />
	<input name="joystick2left" type="axis" id="3" value="-1" code="3" />
	<input name="joystick2up" type="axis" id="4" value="-1" code="4" />
</inputConfig>
"""
GUID = ET.fromstring(ENTRY).get("deviceGUID")


def log(text):
    with contextlib.suppress(OSError):
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as file:
            file.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")


switch2gc.log = log


def can_pair():
    """Whether there is Bluetooth for it, and no driver in Linux that makes this unnecessary."""
    return not switch2gc.has_driver() and switch2gc.adapter() is not None


def paired_here():
    return switch2gc.paired(APP).exists()


def game_running():
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
        os.kill(int(json.loads(RUN.read_text())["pid"]), 0)
        return True
    with contextlib.suppress(OSError):
        return switch2_profiles.emulator_running()
    return False


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path = path.resolve()
    unfinished = path.with_name(f".{path.name}.switch2-new")
    try:
        unfinished.write_bytes(data)
        if path.exists():
            os.chmod(unfinished, path.stat().st_mode & 0o7777)
        os.replace(unfinished, path)
    finally:
        with contextlib.suppress(OSError):
            unfinished.unlink()


def button_list():
    """EmulationStation's list of controllers; an empty one when there is no file yet, None when it is damaged."""
    try:
        if not ES_INPUT.exists() or not ES_INPUT.stat().st_size:
            return ET.Element("inputList")
        return ET.parse(ES_INPUT).getroot()
    except (OSError, ET.ParseError) as error:
        log(f"{ES_INPUT}: {error!r}")
        return None


def save_buttons(root):
    ET.indent(root, "\t")
    write(ES_INPUT, b'<?xml version="1.0"?>\n' + ET.tostring(root, encoding="utf-8") + b"\n")


def add_buttons():
    """Adds the button setup unless this controller has one. False when the list is damaged, and was left alone."""
    root = button_list()
    if root is None:
        return False
    if not any(entry.get("deviceGUID") == GUID for entry in root.iter("inputConfig")):
        root.append(ET.fromstring(ENTRY))
        save_buttons(root)
    return True


def remove_buttons():
    """Takes our button setup out, unless another app has this controller paired and needs it."""
    root = button_list()
    if root is None or switch2gc.shared(APP):
        return
    ours = [entry for entry in root.findall("inputConfig") if entry.get("deviceGUID") == GUID and entry.get("by") == APP]
    for entry in ours:
        root.remove(entry)
    if ours:
        save_buttons(root)


def restart_helper():
    """Starts our own helper again. Another app's is never touched: whichever has the lock serves every controller."""
    if SERVICE.is_file():
        subprocess.run(["bash", str(SERVICE), "gamecube"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=False)


def pair(report):
    """Pairs a controller, sets up its buttons and starts the helper. Returns True when the buttons are set up too."""
    if game_running():
        raise switch2.AddonError("Close the game or emulator first, then pair the controller.")
    stop, done = threading.Event(), {}

    def work():
        try:
            done["pair"] = switch2gc.pair(lambda text: done.update(text=text), stop)
        except switch2gc.Problem as error:
            done["problem"] = str(error)
        except Exception as error:  # noqa: BLE001 - shown in the window instead of ending the thread silently
            log(f"pairing: {error!r}")
            done["problem"] = f"Pairing stopped with an error: {error}"

    thread = threading.Thread(target=work, name="pairing", daemon=True)
    thread.start()
    shown, passed = None, 0
    try:
        while thread.is_alive():
            thread.join(0.25)
            report.check()
            passed += 1
            if done.get("text") != shown:
                shown = done["text"]
                report.message(shown)
            report.percent(min(95, passed * 95 // 260))  # it looks for a minute
    finally:
        stop.set()
        thread.join(40)  # it lets go of the controller first
    if "pair" not in done:
        raise switch2.AddonError(done.get("problem", "Pairing did not finish. Try again."))
    write(switch2gc.paired(APP), switch2gc.add(APP, *done["pair"]).encode())
    buttons = add_buttons()
    restart_helper()
    return buttons


def turn_off():
    """Forgets the controllers paired here. The helper ends by itself. Those paired in another app keep working there."""
    with contextlib.suppress(FileNotFoundError):
        switch2gc.paired(APP).unlink()
    with contextlib.suppress(OSError):
        switch2gc.FOLDER.rmdir()  # fails while another app has its list there
    remove_buttons()


if __name__ == "__main__":
    if sys.argv[1:] != ["remove"]:
        sys.exit(__doc__)
    turn_off()
