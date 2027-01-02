# The wireless Switch 2 GameCube controller, and sharing it with Omakasera. A stand-in plays the controller's part.
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run: python3 -m pytest tests/test_gamecube.py     (the last part is from Omakasera's tests/test_switch2gc.py)"""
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
    monkeypatch.setattr(module.switch2gc, "find_and_pair", lambda say, stop, seconds, wanted: say("Found it") or (OURS, 1, 0x2073))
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


def test_pair_and_turn_off(gc):
    gc.ES_INPUT.parent.mkdir(parents=True)
    gc.ES_INPUT.write_text(other())
    assert gc.pair(Report()) == (gc.GC2, True)
    assert json.loads(gc.switch2gc.paired("switch2").read_text()) == [{"address": OURS, "kind": 1, "product": 0x2073}]
    assert entries(gc) == [("Pad", None), ("Nintendo GameCube Controller", "switch2")]
    gc.pair(Report())
    assert len(entries(gc)) == 2
    gc.turn_off()
    assert entries(gc) == [("Pad", None)] and not gc.switch2gc.FOLDER.exists()
    gc.turn_off()


def test_both_kinds_of_controller(gc, monkeypatch):
    gc.pair(Report())
    monkeypatch.setattr(gc.switch2gc, "find_and_pair", lambda say, stop, seconds, wanted: (THEIRS, 1, 0x2069) if 0x2069 in wanted else None)
    assert gc.pair(Report()) == (gc.PRO2, True)
    assert gc.switch2gc.products() == gc.switch2gc.products("switch2") == {gc.GC2, gc.PRO2} and len(gc.switch2gc.saved()) == 2
    assert entries(gc) == [("Nintendo GameCube Controller", "switch2"), ("Nintendo Switch 2 Pro Controller", "switch2")]
    gc.turn_off()
    assert entries(gc) == []


def test_an_older_omakasera_is_noticed(gc):
    assert not gc.old_omakasera()
    theirs(gc)
    assert not gc.old_omakasera() and gc.switch2gc.products() == {gc.GC2}    # a list without "product"
    gc.OMAKASERA.parent.mkdir(parents=True)
    gc.OMAKASERA.write_text("NINTENDO, GC2 = 0x057E, 0x2073")
    assert gc.old_omakasera()
    gc.OMAKASERA.write_bytes((ADDON / "switch2gc.py").read_bytes())
    assert not gc.old_omakasera()


def test_the_button_setups_fit_the_gamepads(gc):
    """Each name in es_input.cfg has the number SDL gives that button: by code, those from 0x120 first."""
    for product, (who, _) in gc.switch2gc.KNOWN.items():
        entry = ET.fromstring(gc.ENTRIES[product])
        assert entry.get("deviceName") == who["name"]
        assert gc.GUIDS[product] == "".join(f"{who[k] & 255:02x}{who[k] >> 8:02x}0000" for k in ("bus", "vendor", "product", "version"))
        keys = sorted(who["keys"], key=lambda k: (k < 0x120, k))
        axes = sorted(a for a in who["axes"] if a < 16)
        for item in entry:
            order = {"button": keys, "axis": axes}.get(item.get("type"))
            assert order is None or order[int(item.get("id"))] == int(item.get("code")), (who["name"], item.get("name"))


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
    assert gc.pair(Report()) == (gc.GC2, False)
    gc.turn_off()
    assert gc.ES_INPUT.read_text() == "<inputList><broken"


def test_nothing_changes_when_it_fails_or_is_cancelled(gc, monkeypatch):
    def fail(say, stop, seconds, wanted=()):
        raise gc.switch2gc.Problem("No controller")
    monkeypatch.setattr(gc.switch2gc, "find_and_pair", fail)
    with pytest.raises(gc.switch2.AddonError, match="No controller"):
        gc.pair(Report())
    monkeypatch.setattr(gc.switch2gc, "find_and_pair", lambda say, stop, seconds, wanted: stop.wait(20) and fail(0, 0, 0))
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


# ---------------------------------------------------------------- the Pro Controller
# which bit is which button, from a project that was tried with a real one (switch2-controllers-linux, ngc/protocol.py)
BITS = {"y": 0, "x": 1, "b": 2, "a": 3, "r": 6, "zr": 7, "minus": 8, "plus": 9, "rstick": 10, "lstick": 11, "home": 12,
        "screenshot": 13, "ddown": 16, "dup": 17, "dright": 18, "dleft": 19, "l": 22, "zl": 23}


@pytest.mark.parametrize("product", [0x2069, 0x2073])
def test_each_button_arrives_as_itself_in_a_game(gc, product, monkeypatch, tmp_path):
    """From the bit the controller sends, through the gamepad and EmulationStation's setup, to the emulator's key."""
    spec = importlib.util.spec_from_file_location("pads", ADDON / "switch2-pads.py")
    pads = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pads)
    config = tmp_path / "qt-config.ini"
    config.write_text("[Controls]\n")
    who, _ = gc.switch2gc.KNOWN[product]
    gc.add_buttons(product)
    monkeypatch.setattr(pads.settings, "QT_CONFIG", str(config))
    monkeypatch.setattr(pads, "INPUT_FILES", [str(gc.ES_INPUT)])
    monkeypatch.setattr(sys, "argv", ["pads", "game"])
    monkeypatch.setenv("SWITCH2_PLAYERS", json.dumps([{"name": who["name"], "guid": gc.GUIDS[product]}]))
    assert pads.main() == 0
    written = dict(line.split("=", 1) for line in config.read_text().splitlines() if line.startswith("player_0_button"))
    keys = sorted(who["keys"], key=lambda k: (k < 0x120, k))
    order = sorted(a for a in who["axes"] if a < 16)
    for name, bit in BITS.items():
        if product == 0x2073 and name in ("rstick", "lstick"):
            continue
        name = "minus" if product == 0x2073 and bit == 8 else name
        bit = 14 if product == 0x2073 and name == "minus" else bit    # its C is Minus
        report = bytearray(63)
        report[4:8] = (1 << bit).to_bytes(4, "little")
        down, axes = gc.switch2gc.read(bytes(report), product=product)
        value = written[f"player_0_button_{name}"]
        if "hat:" in value:
            direction = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}[axes[16], axes[17]]
            assert value.endswith(f'direction:{direction}"')
        elif ",axis:" in value:
            assert axes[order[int(value.split("axis:")[1].split(",")[0])]] == 4095, name
        else:
            assert down[keys[int(value.split("button:")[1].strip('"'))]] == 1, name


def test_it_answers_like_omakaseras_stand_in(gc):
    """The whole connection: start, the gamepad, a button, with a Pro Controller that answers as documented."""
    import socket
    import struct
    import types
    ours, far = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    asked = []

    def controller():
        memory = {0x13000: bytes(18) + struct.pack("<HH", 0x57E, 0x2069) + bytes(42), 0x130A8: b"\xff" * 9, 0x130E8: b"\xff" * 9,
                  0x1FC040: b"\xff" * 11, 0x1FC060: b"\xff" * 11, 0x1FC080: b"\xff" * 11}
        while data := far.recv(1024):
            if data[0] == 0x02:
                far.send(struct.pack("<BH", 3, 512))
            elif data[0] == 0x04:
                far.send(struct.pack("<BBHB", 1, 4, 1, 0x0A))
            elif data[0] == 0x12:
                far.send(b"\x13")
            elif data[0] == 0x52:
                number, sub, body = data[3], data[6], data[11:]
                out = bytes(4)
                if (number, sub) == (2, 4):
                    at = struct.unpack_from("<I", body, 4)[0]
                    asked.append(at)
                    out = bytes([body[0], 0, 0, 0]) + body[4:8] + memory[at][:body[0]]
                far.send(struct.pack("<BH", 0x1B, 0x1A) + bytes([number, 1, 1, sub, 0, 0, 0, 0]) + out)
    threading.Thread(target=controller, daemon=True).start()
    made = {}

    class UInput:
        def __init__(self, events, **ids):
            made.update(events=events, ids=ids, sent=[])

        def write(self, *event):
            made["sent"].append(event)

        def syn(self):
            pass

        def close(self):
            pass
    sys.modules["evdev"] = types.SimpleNamespace(UInput=UInput, AbsInfo=lambda *a: a)
    try:
        c = gc.switch2gc.Controller(ours)
        c.start()
        assert c.product == 0x2069 and 0x13140 not in asked    # that's the GameCube triggers
        c.wake()
        assert made["ids"]["name"] == "Nintendo Switch 2 Pro Controller" and made["ids"]["product"] == 0x2069
        assert {a[0] for a in made["events"][3]} == gc.switch2gc.WHO_PRO["axes"]
        c.handle(bytes(4) + (1 << 23).to_bytes(4, "little") + bytes(55))
        assert (1, 0x138, 1) in made["sent"]
        c.close()
    finally:
        del sys.modules["evdev"]
        far.close()


# ---------------------------------------------------------------- beside joined Joy-Cons
PAIR = "Nintendo Switch Combined Joy-Cons"
PRO, CUBE, OLD_PRO = "Nintendo Switch 2 Pro Controller", "Nintendo GameCube Controller", "Pro Controller"
L, R, OLD_L, OLD_R = "Joy-Con (L)", "Joy-Con (R)", "Nintendo Switch Left Joy-Con", "Nintendo Switch Right Joy-Con"


@pytest.mark.parametrize("given, wanted", [
    ([PRO, L, R, PAIR], [PRO, PAIR]),
    ([L, R, PAIR, PRO], [PAIR, PRO]),
    ([L, PRO, R, PAIR], [PAIR, PRO]),
    ([OLD_L, OLD_R, PAIR, PRO], [PAIR, PRO]),
    ([OLD_L, CUBE, OLD_R, L, R, PAIR, PAIR], [PAIR, CUBE, PAIR]),
    ([PAIR, PRO], [PAIR, PRO]),
    ([L, R, PRO], [L, R, PRO]),
    ([PRO, OLD_PRO, CUBE], [PRO, OLD_PRO, CUBE]),
])
def test_wireless_controllers_beside_joy_cons(gc, given, wanted):
    """Only the halves of a joined pair are left out; every other controller stays a player, in its order."""
    spec = importlib.util.spec_from_file_location("pads", ADDON / "switch2-pads.py")
    pads = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pads)
    assert [player["name"] for player in pads.without_halves([{"name": name} for name in given])] == wanted


def test_a_game_with_all_of_them(gc, monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("pads", ADDON / "switch2-pads.py")
    pads = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pads)
    config = tmp_path / "qt-config.ini"
    config.write_text("[Controls]\n")
    gc.add_buttons(gc.PRO2)
    root = ET.parse(gc.ES_INPUT).getroot()
    pair = "060000007e0500000820000000000000"
    root.append(ET.fromstring(f'<inputConfig type="joystick" deviceName="{PAIR}" deviceGUID="{pair}"><input name="a" type="button" id="1" value="1" /></inputConfig>'))
    gc.save_buttons(root)
    monkeypatch.setattr(pads.settings, "QT_CONFIG", str(config))
    monkeypatch.setattr(pads, "INPUT_FILES", [str(gc.ES_INPUT)])
    monkeypatch.setattr(sys, "argv", ["pads", "game"])
    monkeypatch.setenv("SWITCH2_PLAYERS", json.dumps([
        {"name": L, "guid": "050000007e0500000620000001000000"}, {"name": PRO, "guid": gc.GUIDS[gc.PRO2]},
        {"name": R, "guid": "050000007e0500000720000001000000"}, {"name": PAIR, "guid": pair}]))
    assert pads.main() == 0
    written = dict(line.split("=", 1) for line in config.read_text().splitlines() if line.startswith("player_"))
    assert pair in written["player_0_button_a"] and written["player_0_type"] == "1"                # Dual Joy-Cons
    assert gc.GUIDS[gc.PRO2] in written["player_1_button_a"] and written["player_1_type"] == "0"    # Pro Controller
    assert written["player_2_connected"] == "false"
