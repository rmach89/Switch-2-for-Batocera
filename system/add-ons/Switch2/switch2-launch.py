#!/usr/bin/env python3
# Switch 2 for Batocera: starts a game from EmulationStation.
# SPDX-License-Identifier: GPL-2.0-or-later
# The Batocera launcher hand-off is ported from PS5 on Batocera (github.com/rmach89/ps5bato).
"""switch2-launch.py launch <EmulationStation's options>   start a game (EmulationStation's command)
switch2-launch.py run                                    (called by Batocera's launcher through launcher/)
switch2-launch.py stop                                   end the running game (the exit hotkey)

A game is handed to Batocera's own launcher (batocera-launch, or emulatorlauncher on Batocera 43 and older), so
its exit hotkey, controller, power, TDP, CPU and video mode options apply. If that launcher is missing or does not
get to the game, the game starts directly, with the exit hotkey and those options applied here instead.
Launch.sh then picks the game file, applies the ES settings and controllers, and runs the emulator."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import power  # noqa: E402

USERDATA = Path(os.environ.get("USERDATA", "/userdata"))
HOME = Path(os.path.dirname(os.path.realpath(__file__)))
BATOCERA_CONF = Path(os.environ.get("BATOCERA_CONF", USERDATA / "system/batocera.conf"))
LAUNCH = HOME / "Launch.sh"
SELECTED = HOME / "selected-emulator"
CONF = HOME / "switch2.conf"
RUN = Path(os.environ.get("SWITCH2_RUN", "/var/run/switch2-game.json"))
LOG = Path(os.environ.get("SWITCH2_LOG_DIR", USERDATA / "system/logs")) / "switch2-launch.log"
ERROR_FILE = Path(os.environ.get("SWITCH2_ERROR_FILE", "/tmp/launch_error.log"))
SYSTEM = "switch2"

# ES emulator -> its cores, which are the add-on's builds; the first is the emulator's default
EMULATORS = {"eglantine": ("standard", "pgo", "pokedinner", "orchid_standard", "orchid_pgo", "eden_nx2"),
             "lichii": ("lichii_standard", "lichii_pgo", "fritchii", "hortensia_pgo", "hortensia_standard")}
NO_NX = ("fritchii",)
BUILDS = {core for cores in EMULATORS.values() for core in cores}


def read_conf():
    values = {}
    with contextlib.suppress(OSError):
        for line in CONF.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    return values


def read_batocera(rom):
    """(system's values, game's values) from batocera.conf, as EmulationStation writes them."""
    game = os.path.basename(rom.rstrip("/")).replace("=", "").replace("#", "")
    prefixes = (f"{SYSTEM}.", f'{SYSTEM}["{game}"].')
    layers = ({}, {})
    with contextlib.suppress(OSError):
        for line in BATOCERA_CONF.read_text(encoding="utf-8", errors="replace").splitlines():
            for layer, prefix in zip(layers, prefixes):
                if line.startswith(prefix) and "=" in line[len(prefix):]:
                    key, value = line[len(prefix):].split("=", 1)
                    value = value.strip()
                    if value and value not in ("auto", "default"):
                        layer[key.strip()] = value
    return layers


def read_shared():
    with contextlib.suppress(OSError):
        lines = BATOCERA_CONF.read_text(encoding="utf-8", errors="replace").splitlines()
        pairs = (line.split("=", 1) for line in lines if line.startswith(("global.", "system.cpu.")) and "=" in line)
        return {key.strip(): value.strip() for key, value in pairs}
    return {}


def build_for(rom):
    """The chosen build, or Lichii for a .nx game (NX archive) when the chosen one can't open those."""
    build = chosen_build(rom)
    if build in NO_NX and rom.lower().endswith(".nx"):
        for other in ("lichii_pgo", "lichii_standard"):
            if (HOME / f"{other}.AppImage").is_file():
                return other
    return build


def chosen_build(rom):
    """The build for a game: its own choice in ES (Emulator, or the older Emulator build option), then the
    system's, then the default chosen in Switch 2 Manager, then Eglantine."""
    system, game = read_batocera(rom)
    for layer in (game, system):
        core = layer.get("core", "").replace("-", "_")
        emulator = layer.get("emulator", "")
        if core in BUILDS:
            return core
        if emulator in EMULATORS:
            return EMULATORS[emulator][0]
        if layer.get("eglantine_build", "").replace("-", "_") in BUILDS:
            return layer["eglantine_build"].replace("-", "_")
    with contextlib.suppress(OSError):
        chosen = SELECTED.read_text().strip()
        if chosen in BUILDS:
            return chosen
    return "standard"


def read_options(arguments):
    options, index = {}, 0
    while index < len(arguments):
        if arguments[index].startswith("-") and index + 1 < len(arguments):
            options[arguments[index].lstrip("-")] = arguments[index + 1]
            index += 2
        else:
            index += 1
    return options


def players(options):
    """The controllers EmulationStation gave, player by player: [{name, guid, index, path}]."""
    found = []
    for player in range(1, 9):
        name, guid = options.get(f"p{player}name"), options.get(f"p{player}guid")
        if name and guid:
            found.append({"name": name, "guid": guid, "index": options.get(f"p{player}index", ""),
                          "path": options.get(f"p{player}devicepath", "")})
    return found


def hotkeys(*arguments):
    tool = shutil.which("hotkeygen")
    if tool:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run([tool, *arguments], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                           check=False)


def launch_failed(text):
    """EmulationStation shows this file when the command ends with 250."""
    with contextlib.suppress(OSError):
        ERROR_FILE.write_text(text, encoding="utf-8")
    print(text, file=sys.stderr)
    return 250


def stop_command():
    return f"{sys.executable} {HOME / 'switch2-launch.py'} stop"


# ------------------------------------------------------- Switch 2 Apps

@contextlib.contextmanager
def mouse_pointer():
    """The mouse pointer, which Batocera hides in EmulationStation, for as long as a window is open."""
    tool = shutil.which("batocera-mouse")

    def pointer(state):
        if tool:
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                subprocess.run([tool, state], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=10, check=False)

    pointer("show")
    try:
        yield
    finally:
        pointer("hide")


APPS = ("eglantine", "pokedinner", "orchid", "eden_nx2", "lichii", "fritchii", "hortensia")


def open_app(path):
    """An entry of the Switch 2 Apps folder (made by switch2.py): opens that emulator's window, or Switch 2 Manager,
    and waits for it to close, so EmulationStation comes back afterwards as after a game."""
    try:
        target = Path(path).read_text(encoding="utf-8", errors="replace").strip().lower()
    except OSError:
        target = ""
    if target == "manager":
        # no exit hotkey: it could cut off an update; the window closes with X
        with mouse_pointer():
            return subprocess.run([sys.executable, str(HOME / "switch2-manager")], stdin=subprocess.DEVNULL,
                                  check=False).returncode
    if target not in APPS:
        return launch_failed(f"This Switch 2 Apps entry names nothing to open ({target or 'empty'}).")
    process = None

    def forward(*_):
        if process is not None and process.poll() is None:
            stop()

    signal.signal(signal.SIGTERM, forward)
    hotkeys("--new-context", "switch2", json.dumps({"exit": stop_command()}))
    try:
        # a process group of its own, so the exit hotkey ends the window and everything it started
        process = subprocess.Popen(["bash", str(HOME / "switch2-open.sh"), target], stdin=subprocess.DEVNULL,
                                   env=dict(os.environ, SWITCH2_FOREGROUND="1"), start_new_session=True)
        with contextlib.suppress(OSError):
            RUN.write_text(json.dumps({"pid": process.pid}))
        with mouse_pointer():
            process.wait()
    finally:
        hotkeys("--default-context")
        with contextlib.suppress(OSError):
            RUN.unlink()
    return 0


# ------------------------------------------------------- Batocera's launcher

def launch(arguments):
    options = read_options(arguments)
    rom = options.get("rom", "")
    if not rom or not os.path.exists(rom):
        return launch_failed("This Switch 2 game was not found.")
    with contextlib.suppress(OSError):
        ERROR_FILE.unlink()
    if rom.lower().endswith(".switch2app"):
        return open_app(rom)
    code = launch_through_batocera(options)
    if code is not None:
        return code
    return run_game(options)


def launch_through_batocera(options):
    """Has Batocera's own launcher start the game. Returns None when that did not work and the game still has to
    be started."""
    tool = shutil.which("batocera-launch") or shutil.which("emulatorlauncher")
    if not tool or read_conf().get("BATOCERA_LAUNCHER", "yes").lower() in ("0", "no", "off", "false"):
        return None
    system, _ = read_batocera(options["rom"])
    if not system.get("emulator"):
        # Batocera's launcher stops when the system has no emulator chosen
        set_default_emulator()
    command = [tool]
    for name, value in {**options, "system": SYSTEM, "emulator": "switch2", "core": build_for(options["rom"])}.items():
        command += [f"-{name}", value]
    started = Path(tempfile.mkdtemp(prefix="switch2-launch-")) / "started"
    script = str(HOME / "switch2-launch.py")
    environment = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(filter(None, (str(HOME / "launcher"), os.environ.get("PYTHONPATH")))),
        "PYTHONDONTWRITEBYTECODE": "1",
        "SWITCH2_SCRIPT": script,
        "SWITCH2_STOP": stop_command(),
        "SWITCH2_STARTED": str(started),
        "SWITCH2_OPTIONS": json.dumps(options),
    }
    process, cancelled = None, False

    def forward(*_):
        nonlocal cancelled
        cancelled = True
        if process is not None and process.poll() is None:
            stop()
            process.terminate()

    signal.signal(signal.SIGTERM, forward)
    try:
        process = subprocess.Popen(command, env=environment)
        deadline = time.monotonic() + 60
        while process.poll() is None and not started.exists():
            if time.monotonic() > deadline:
                print(f"{tool} did not get to the game within a minute", file=sys.stderr)
                process.terminate()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    process.wait(10)
                process.kill()
                break
            time.sleep(0.1)
        code = process.wait()
        if started.exists():
            # the game ran; a problem is already in ERROR_FILE for EmulationStation
            return 250 if ERROR_FILE.is_file() else code
        if cancelled:
            return 0
        print(f"{tool} did not start the game (exit code {code}); starting it directly", file=sys.stderr)
        return None
    except OSError as error:
        print(f"{tool}: {error}", file=sys.stderr)
        return None
    finally:
        shutil.rmtree(started.parent, ignore_errors=True)


def set_default_emulator():
    build = build_for("")
    emulator = next(name for name, cores in EMULATORS.items() if build in cores)
    tool = shutil.which("batocera-settings-set")
    if tool:
        for key, value in ((f"{SYSTEM}.emulator", emulator), (f"{SYSTEM}.core", build)):
            subprocess.run([tool, key, value], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def run_for_batocera():
    """Called by Batocera's launcher through the plug-ins in launcher/."""
    Path(os.environ["SWITCH2_STARTED"]).touch()
    options = json.loads(os.environ["SWITCH2_OPTIONS"])
    for name in ("SWITCH2_STARTED", "SWITCH2_OPTIONS", "SWITCH2_SCRIPT", "SWITCH2_STOP"):
        os.environ.pop(name, None)
    paths = [path for path in os.environ.pop("PYTHONPATH", "").split(os.pathsep)
             if path and path != str(HOME / "launcher")]
    if paths:
        os.environ["PYTHONPATH"] = os.pathsep.join(paths)
    return run_game(options, batocera=True)


# ---------------------------------------------------------------- the game

def last_error():
    with contextlib.suppress(OSError):
        lines = [line for line in LOG.read_text(errors="replace").splitlines() if "ERROR:" in line]
        if lines:
            return re.sub(r"^\[Switch2\] ERROR: ", "", lines[-1]).strip()
    return ""


def run_game(options, batocera=False):
    """Starts Launch.sh. batocera: Batocera's launcher called us, and takes care of hotkeys, power and video
    mode."""
    rom = options["rom"]
    environment = dict(os.environ)
    environment["SWITCH2_BUILD"] = build_for(rom)
    environment["SWITCH2_PLAYERS"] = json.dumps(players(options))
    environment["SWITCH2_RUN"] = str(RUN)
    environment.update({key: value for key, value in read_conf().items() if key.startswith(("SDL_", "QT_"))})
    process = None

    def forward(*_):
        stop()
        if process is not None and process.poll() is None:
            process.terminate()

    signal.signal(signal.SIGTERM, forward)
    own = {} if batocera else {name: value for name, value in {**read_batocera(rom)[0], **read_batocera(rom)[1]}.items()
                               if name in power.NAMES}
    with contextlib.nullcontext() if batocera else power.applied(own, read_shared()) as processors:
        if processors:
            with contextlib.suppress(OSError):
                os.sched_setaffinity(0, processors)  # the game inherits this
        if not batocera:
            hotkeys("--new-context", "switch2", json.dumps({"exit": stop_command()}))
        try:
            process = subprocess.Popen(["bash", str(LAUNCH), rom], env=environment, stdin=subprocess.DEVNULL)
            code = process.wait()
        finally:
            if not batocera:
                hotkeys("--default-context")
    try:
        stopped = json.loads(RUN.read_text()).get("stopped", False)
    except (OSError, ValueError):
        stopped = False
    with contextlib.suppress(OSError):
        RUN.unlink()
    if code == 0 or stopped or code in (-signal.SIGTERM, 128 + signal.SIGTERM):
        return 0
    reason = last_error() or f"The emulator stopped with exit code {code}."
    return launch_failed(f"{reason}\n\nFull log: {LOG}")


def stop():
    """Ends the running game: the exit hotkey, or EmulationStation stopping it."""
    try:
        state = json.loads(RUN.read_text())
        pid = int(state["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0
    state["stopped"] = True
    with contextlib.suppress(OSError):
        RUN.write_text(json.dumps(state))
    # the emulator runs in a process group of its own, with the AppImage's children
    for sig, wait in ((signal.SIGTERM, 5), (signal.SIGKILL, 0)):
        with contextlib.suppress(OSError):
            os.killpg(pid, sig)
        for _ in range(wait * 10):
            try:
                os.killpg(pid, 0)
            except OSError:
                return 0
            time.sleep(0.1)
    return 0


def main(arguments):
    command = arguments[0] if arguments else ""
    if command == "launch":
        return launch(arguments[1:])
    if command == "run":
        return run_for_batocera()
    if command == "stop":
        return stop()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
