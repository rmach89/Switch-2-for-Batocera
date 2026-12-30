# The wireless Switch 2 GameCube controller, and sharing it with Omakasera. A stand-in plays the controller's part.
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run: python3 -m pytest tests/test_gamecube.py     (the last part is from Omakasera's tests/test_switch2gc.py)"""
import hashlib
import importlib
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "system/add-ons/Switch2"
SERVICE = ROOT / "system/services/switch2"
OURS, THEIRS = "98:E2:55:C2:16:88", "5F:11:85:EB:F1:48"
sys.path.insert(0, str(ADDON))


@pytest.fixture
def gc(tmp_path, monkeypatch):
    """switch2_gamecube, with everything in a folder of its own."""
    monkeypatch.setenv("USERDATA", str(tmp_path))
    monkeypatch.setenv("SWITCH2_RUN", str(tmp_path / "run.json"))
    for name in ("switch2", "switch2_profiles", "switch2gc", "switch2_gamecube"):
        sys.modules.pop(name, None)
    module = importlib.import_module("switch2_gamecube")
    for name in ("IN_USE", "PAIRING"):
        monkeypatch.setattr(module.switch2gc, name, str(tmp_path / name))
    monkeypatch.setattr(module, "restart_helper", lambda: None)
    monkeypatch.setattr(module.switch2gc, "find_and_pair", lambda say, stop, seconds: say("Found it") or (OURS, 1))
    return module


class Report:
    def __init__(self, cancel=None):
        self.said, self.cancel = [], cancel

    def message(self, text):
        self.said.append(text)

    def percent(self, value):
        assert 0 <= value <= 95

    def check(self):
        if self.cancel:
            raise self.cancel


def theirs(gc):
    path = gc.switch2gc.paired("omakasera")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([{"address": THEIRS, "kind": 1}]))
    return path


def entries(gc):
    return [(e.get("deviceName"), e.get("by")) for e in ET.parse(gc.ES_INPUT).getroot().iter("inputConfig")]


def other(by=None):
    entry = '<inputConfig type="joystick" deviceName="Pad" deviceGUID="03"><input name="a" type="button" id="0" value="1" /></inputConfig>'
    return f"<inputList>{entry}</inputList>" if by is None else by


def test_the_helper_is_omakaseras_file_unchanged():
    assert hashlib.sha256((ADDON / "switch2gc.py").read_bytes()).hexdigest() == \
        "add524254fab71dba73119886ac7398a5ff8fd02e510d6a33d9b7faa6fbda637"


def test_pair_and_turn_off(gc):
    gc.ES_INPUT.parent.mkdir(parents=True)
    gc.ES_INPUT.write_text(other())
    assert gc.pair(Report()) is True
    assert json.loads(gc.switch2gc.paired("switch2").read_text()) == [{"address": OURS, "kind": 1}]
    assert entries(gc) == [("Pad", None), ("Nintendo GameCube Controller", "switch2")]
    gc.pair(Report())
    assert len(entries(gc)) == 2
    gc.turn_off()
    assert entries(gc) == [("Pad", None)] and not gc.switch2gc.FOLDER.exists()
    gc.turn_off()


def test_the_guid_is_the_gamepads(gc):
    who = gc.switch2gc.WHO
    assert gc.GUID == "".join(f"{who[k] & 255:02x}{who[k] >> 8:02x}0000" for k in ("bus", "vendor", "product", "version"))


def test_omakaseras_list_and_buttons_are_left_alone(gc):
    path = theirs(gc)
    before = path.read_bytes()
    gc.ES_INPUT.parent.mkdir(parents=True)
    gc.ES_INPUT.write_text(f"<inputList>{gc.ENTRY.replace('by=\"switch2\"', 'by=\"omakasera\"')}</inputList>")
    gc.pair(Report())
    assert entries(gc) == [("Nintendo GameCube Controller", "omakasera")] and len(gc.switch2gc.saved()) == 2
    gc.turn_off()
    assert entries(gc) == [("Nintendo GameCube Controller", "omakasera")] and path.read_bytes() == before
    path.unlink()
    gc.turn_off()
    assert entries(gc) == [("Nintendo GameCube Controller", "omakasera")]


def test_our_buttons_stay_while_omakasera_needs_them(gc):
    gc.pair(Report())
    path = theirs(gc)
    gc.turn_off()
    assert entries(gc) == [("Nintendo GameCube Controller", "switch2")]
    path.unlink()
    gc.turn_off()
    assert entries(gc) == []


def test_a_damaged_list_of_controllers_is_left_alone(gc):
    gc.ES_INPUT.parent.mkdir(parents=True)
    gc.ES_INPUT.write_text("<inputList><broken")
    assert gc.pair(Report()) is False
    gc.turn_off()
    assert gc.ES_INPUT.read_text() == "<inputList><broken"


def test_nothing_changes_when_it_fails_or_is_cancelled(gc, monkeypatch):
    def fail(say, stop, seconds):
        raise gc.switch2gc.Problem("No controller")
    monkeypatch.setattr(gc.switch2gc, "find_and_pair", fail)
    with pytest.raises(gc.switch2.AddonError, match="No controller"):
        gc.pair(Report())
    monkeypatch.setattr(gc.switch2gc, "find_and_pair", lambda say, stop, seconds: stop.wait(20) and fail(0, 0, 0))
    with pytest.raises(gc.switch2.Cancelled):
        gc.pair(Report(gc.switch2.Cancelled()))
    assert not gc.paired_here() and not gc.ES_INPUT.exists()
    with gc.switch2gc.held(gc.switch2gc.PAIRING) as free:
        assert free


def test_not_during_a_game(gc):
    gc.RUN.write_text(json.dumps({"pid": os.getpid()}))
    with pytest.raises(gc.switch2.AddonError, match="Close the game"):
        gc.pair(Report())


@pytest.mark.parametrize("guid, swapped", [("050000007e0500007320000001000000", True), ("03000000", False)])
def test_the_big_triggers_are_l_and_r(gc, guid, swapped):
    spec = importlib.util.spec_from_file_location("pads", ADDON / "switch2-pads.py")
    pads = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pads)
    keys = pads.lines_for(ET.fromstring(gc.ENTRY), guid, 0)
    big_l, small_l, big_r, small_r = ("button_l", "button_zl", "button_r", "button_zr") if swapped else \
        ("button_zl", "button_l", "button_zr", "button_r")
    assert ",axis:2," in keys[big_l] and ",axis:5," in keys[big_r]
    assert keys[small_l].endswith("button:5") and keys[small_r].endswith("button:6")
    assert keys["button_a"].endswith("button:0") and keys["button_minus"].endswith("button:2")
    assert keys["button_home"].endswith("button:11") and "hat:0,direction:up" in keys["button_dup"]


# ---------------------------------------------------------------- the service, with real helper processes
def test_service_and_uninstaller_leave_omakaseras_helper_alone(gc, tmp_path):
    addon = tmp_path / "system/add-ons/Switch2"
    addon.parent.mkdir(parents=True)
    subprocess.run(["cp", "-a", str(ADDON), str(addon)], check=True)
    services = tmp_path / "system/services"
    services.mkdir()
    (services / "switch2").write_bytes(SERVICE.read_bytes())
    pid_file = tmp_path / "ours.pid"
    environment = os.environ | {"USERDATA": str(tmp_path), "GC_PID": str(pid_file), "THEME_ROOTS": str(tmp_path / "none"),
                                "APPS_SYS": str(tmp_path / "apps"), "LOGO_DEST": str(tmp_path / "none/logos/x.png"),
                                "SWITCH2_NO_THEME_ART": "1", "OMK_MODULES": str(tmp_path)}

    def service(what):
        subprocess.run(["bash", str(SERVICE), what], env=environment, check=True)

    def running(pid):
        try:
            return "zombie" not in Path(f"/proc/{pid}/status").read_text()
        except OSError:
            return False
    path = theirs(gc)
    omakasera = subprocess.Popen([sys.executable, str(ADDON / "switch2gc.py"), "omakasera"], env=environment)
    try:
        service("start")
        assert not pid_file.exists()                           # nothing paired here
        gc.pair(Report())
        service("gamecube")
        until(lambda: pid_file.exists() and pid_file.read_text().strip())
        first = int(pid_file.read_text())
        until(lambda: b"switch2gc.py\0switch2\0" in Path(f"/proc/{first}/cmdline").read_bytes())
        service("start")                                       # an update: the new one replaces the old one
        until(lambda: pid_file.exists() and pid_file.read_text().strip() not in ("", str(first)))
        second = int(pid_file.read_text())
        until(lambda: not running(first))
        assert running(second) and omakasera.poll() is None
        subprocess.run(["bash", str(addon / "Uninstall-Switch2.sh"), "--yes"], env=environment, check=True,
                       stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        until(lambda: not running(second))
        assert omakasera.poll() is None and path.exists() and not gc.paired_here() and not addon.exists()
        assert entries(gc) == [("Nintendo GameCube Controller", "switch2")]    # Omakasera's controller needs it
        pid_file.write_text(str(omakasera.pid))                # an old number that is another program's now
        service("stop")
        time.sleep(.3)
        assert omakasera.poll() is None
        path.unlink()
        assert omakasera.wait(15) == 0
    finally:
        omakasera.kill()


# ---------------------------------------------------------------- beside another app (from Omakasera's tests)
def until(what):
    for _ in range(500):
        try:
            if what():
                return
        except OSError:
            pass
        time.sleep(.02)
    raise AssertionError("it took too long")


def test_one_helper_at_a_time(gc, monkeypatch):
    """The second waits, takes over when the first is turned off, and lets go while an app is pairing."""
    switch2gc, running, helpers = gc.switch2gc, [], {}
    monkeypatch.setattr(switch2gc, "STANDBY", .1)

    def serve(going):
        me = threading.current_thread().name
        running.append(me)
        assert len(running) == 1
        while going():
            time.sleep(.01)
        running.remove(me)
    monkeypatch.setattr(switch2gc, "serve", serve)
    theirs(gc)
    for app in ("omakasera", "switch2"):
        switch2gc.paired(app).write_text(json.dumps([{"address": OURS, "kind": 1}]))
        helpers[app] = threading.Thread(target=switch2gc.main, args=(app,), name=app, daemon=True)
        helpers[app].start()
        until(lambda: running == ["omakasera"])
    gc.pair(Report())                                          # the running one lets go for this
    until(lambda: running)
    first = running[0]
    switch2gc.paired(first).unlink()
    helpers[first].join(5)
    (left,) = {"omakasera", "switch2"} - {first}
    until(lambda: running == [left])
    switch2gc.paired(left).unlink()
    helpers[left].join(5)
    assert running == [] and not any(h.is_alive() for h in helpers.values())


def test_pairing_waits_its_turn(gc, monkeypatch):
    monkeypatch.setattr(gc.switch2gc, "YIELD", .2)
    with gc.switch2gc.held(gc.switch2gc.IN_USE), pytest.raises(gc.switch2.AddonError, match="doesn't let go"):
        gc.pair(Report())
    with gc.switch2gc.held(gc.switch2gc.PAIRING), pytest.raises(gc.switch2.AddonError, match="Finish that first"):
        gc.pair(Report())
