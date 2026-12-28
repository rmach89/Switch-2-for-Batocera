#!/usr/bin/env python3
# Switch 2 for Batocera: games, game list, artwork and settings, for the Switch 2 Manager window.
# SPDX-License-Identifier: GPL-2.0-or-later
# The artwork part is ported from PS5 on Batocera (github.com/rmach89/ps5bato).
"""switch2.py scrape [game ...]     get artwork and details (all games without artwork when none are named)
switch2.py games                  list the Switch 2 games and their title IDs
switch2.py unscraped              how many games have no artwork yet
switch2.py link-saves [build ...]  keep the emulators' saves in /userdata/saves/switch2
switch2.py theme-art [--remove]    add Switch 2 artwork to every installed theme (or take it away)"""

from __future__ import annotations

import contextlib
import fcntl
import fnmatch
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import mix  # noqa: E402
import scraper  # noqa: E402

USERDATA = Path(os.environ.get("USERDATA", "/userdata"))
HOME = USERDATA / "system/add-ons/Switch2"
CONF = HOME / "switch2.conf"
ROMS = Path(os.environ.get("SWITCH2_ROMS", USERDATA / "roms/switch2"))
CONTENT = Path(os.environ.get("SWITCH2_CONTENT", USERDATA / "updates_dlc/switch2-content"))  # updates/, dlc/
OLD_CONTENT = USERDATA / "switch2-content"  # where they were at first
LOGS = USERDATA / "system/logs"
ES_CONFIG = USERDATA / "system/configs/emulationstation"
BATOCERA_CONF = USERDATA / "system/batocera.conf"
UPDATER_CONF = HOME / "updater.conf"
SELECTED = HOME / "selected-emulator"

GAME_SUFFIXES = (".sw2", ".nsp", ".xci", ".nup", ".nx")
MEDIA_DIRS = {"images", "videos", "manuals"}
# The relay that hands out the private artwork repository (rmach89/switch2artwork) and turns sent logs into issues,
# shared with PS5 on Batocera. ARTWORK_RELAY and LOG_RELAY in switch2.conf override it.
ARTWORK_RELAY = "https://ps5bato-log-relay.rmachnowski2000.workers.dev/"
DEFAULT_MIX = "Nintendo Switch 2"

BUILDS = {"standard": "Eglantine", "pgo": "Eglantine PGO", "pokedinner": "PokeDinner",
          "orchid_standard": "Orchid", "orchid_pgo": "Orchid PGO", "eden_nx2": "Eden NX2",
          "lichii_standard": "Lichii", "lichii_pgo": "Lichii PGO", "fritchii": "Fritchii",
          "hortensia_standard": "Hortensia", "hortensia_pgo": "Hortensia PGO"}
# each build's file in the add-on folder
BUILD_FILES = {"standard": "eglantine_standard", "pgo": "eglantine_pgo", "pokedinner": "eglantine_pokedinner",
               "orchid_standard": "orchid_standard", "orchid_pgo": "orchid_pgo", "eden_nx2": "eden_nx2",
               "lichii_standard": "lichii_standard", "lichii_pgo": "lichii_pgo", "fritchii": "fritchii",
               "hortensia_standard": "hortensia_standard", "hortensia_pgo": "hortensia_pgo"}
# the Emulator each build is a Core of in EmulationStation: Lichii and its forks, and Eglantine and the rest
LICHII_GROUP = {"lichii_standard", "lichii_pgo", "fritchii", "hortensia_standard", "hortensia_pgo"}
# Each emulator's own data folder (~/.config/<name>, ~/.local/share/<name>, ~/.cache/<name>), from their source:
# Eglantine and Lichii moved off Eden's "eden" folder (Lichii in build 150), and Orchid 0.12 uses "orchid" for new
# installs. A build that finds only "eden" (an older build, or before its first start) is still using it.
DATA_NAMES = {"standard": ("eglantine",), "pgo": ("eglantine",), "pokedinner": ("pokedinner", "eglantine"),
              "orchid_standard": ("orchid",), "orchid_pgo": ("orchid",), "eden_nx2": ("eden-nx2",),
              "lichii_standard": ("lichii",), "lichii_pgo": ("lichii",), "fritchii": ("fritchii",),
              "hortensia_standard": ("hortensia",), "hortensia_pgo": ("hortensia",)}
# builds that never used Eden's folder
NO_EDEN_FOLDER = {"fritchii", "eden_nx2", "hortensia_standard", "hortensia_pgo"}
CONFIG_ROOT = USERDATA / "system/.config"
DATA_ROOT = USERDATA / "system/.local/share"
CACHE_ROOT = USERDATA / "system/.cache"


def data_folder(build):
    """The name of the folder this build keeps its settings, keys, saves and caches in."""
    names = DATA_NAMES.get(build, ("eglantine",))
    for name in names:
        if (CONFIG_ROOT / name).is_dir() or (DATA_ROOT / name).is_dir():
            return name
    if build not in NO_EDEN_FOLDER and ((CONFIG_ROOT / "eden").is_dir() or (DATA_ROOT / "eden").is_dir()):
        return "eden"
    return names[0]


# ------------------------------------------------- first start: Eden's data
# On its first start, an emulator that moved off Eden's folder asks in a window of its own whether to import Eden's
# data. On Batocera that window can open behind the emulator, which then looks frozen (no clicks, no Alt+F4). So
# the add-on asks first, or from EmulationStation copies (the emulators' own recommended choice, which leaves Eden's
# folder as it is), and records the answer the way the emulator does:
#   "state":  Lichii, Hortensia, Eden NX2 keep <name>.migration/complete or /fresh next to their data folder, and
#             only ask while their config folder is empty
#   "config": Eglantine asks while ~/.config/eglantine doesn't exist
IMPORTERS = {"lichii": "state", "hortensia": "state", "eden-nx2": "state", "eglantine": "config"}


def _has_files(path):
    try:
        return path.is_dir() and any(path.iterdir())
    except OSError:
        return False


def needs_import(build):
    """True if this build would ask to import Eden's data on its next start."""
    name = DATA_NAMES.get(build, ("",))[0]
    style = IMPORTERS.get(name)
    if not style or not (DATA_ROOT / "eden").is_dir():
        return False
    if style == "config":
        return not (CONFIG_ROOT / name).is_dir()
    state = DATA_ROOT / f"{name}.migration"
    if any((state / marker).exists() for marker in ("complete", "fresh", "pending", "journal")):
        return False
    return not _has_files(CONFIG_ROOT / name)


def _remap_paths(config_dir, name):
    """Paths in the copied settings that pointed into Eden's folders now point into the emulator's own."""
    for ini in config_dir.glob("*.ini"):
        try:
            text = ini.read_text(errors="replace")
        except OSError:
            continue
        new = text
        for root in (DATA_ROOT, CONFIG_ROOT, CACHE_ROOT):
            new = re.sub(re.escape(str(root / "eden")) + r'(?=[/"\s]|$)', str(root / name).replace("\\", "\\\\"),
                         new, flags=re.M)
        if new != text:
            ini.write_text(new)


def import_eden_data(build, how):
    """how: "copy" (Eden's data copied to the emulator's own folders) or "fresh" (start without it). Returns a
    message for the log, or raises AddonError."""
    name = DATA_NAMES.get(build, ("",))[0]
    style = IMPORTERS.get(name)
    if not style:
        raise AddonError(f"{BUILDS.get(build, build)} doesn't import Eden's data this way")
    state = DATA_ROOT / f"{name}.migration"
    if how == "fresh":
        if style == "state":
            state.mkdir(parents=True, exist_ok=True)
            (state / "fresh").touch()
        else:
            (CONFIG_ROOT / name).mkdir(parents=True, exist_ok=True)
        return f"{name}: starting fresh, without Eden's data"
    sources = [(root / "eden", root / name) for root in (DATA_ROOT, CONFIG_ROOT, CACHE_ROOT) if (root / "eden").is_dir()]
    needed = sum(folder_size(source) for source, _ in sources)
    free = shutil.disk_usage(USERDATA).free
    if needed > free - (512 << 20):
        raise AddonError(f"not enough free space to copy Eden's data ({needed >> 20} MB needed, {free >> 20} MB free)")
    for source, target in sources:
        # the config folder last and whole, so a copy cut short never looks like a finished one
        stage = target.with_name(target.name + ".switch2-import") if target.parent == CONFIG_ROOT else target
        if stage != target:
            shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True, exist_ok=True)
        # links (the saves link to /userdata/saves/switch2) are copied as links; nothing already there is replaced
        result = subprocess.run(["cp", "-a", "-n", f"{source}/.", f"{stage}/"], capture_output=True, text=True)
        if result.returncode != 0:
            raise AddonError(f"copying {source} failed: {result.stderr.strip()[-300:]}")
        if stage != target:
            _remap_paths(stage, name)
            if target.exists() and not _has_files(target):
                target.rmdir()
            if target.exists():
                subprocess.run(["cp", "-a", "-n", f"{stage}/.", f"{target}/"], check=False)
                shutil.rmtree(stage, ignore_errors=True)
            else:
                stage.rename(target)
    if style == "state":
        state.mkdir(parents=True, exist_ok=True)
        (state / "complete").touch()
    return f"{name}: copied Eden's data ({needed >> 20} MB); Eden's folder is unchanged"


def qt_config(build):
    return CONFIG_ROOT / data_folder(build) / "qt-config.ini"


def all_data_folders():
    """Every emulator data folder there is, each once."""
    names = ["eden"] + [name for names in DATA_NAMES.values() for name in names]
    return [name for name in dict.fromkeys(names) if (CONFIG_ROOT / name).is_dir() or (DATA_ROOT / name).is_dir()]


class AddonError(Exception):
    """A problem to show to the user as is."""


class Cancelled(Exception):
    pass


class Report:
    """Progress sink: prints on a terminal, and the window replaces it."""

    def message(self, text):
        print(text, flush=True)

    def percent(self, value):
        pass

    def check(self):
        """Raises Cancelled when the user gave up."""


class Part(Report):
    """One step of a bigger job: its 0-100% fills the slice start..start+span of the parent's bar."""

    def __init__(self, parent, start, span):
        self.parent, self.start, self.span = parent, start, span

    def message(self, text):
        self.parent.message(text)

    def percent(self, value):
        self.parent.percent(self.start + self.span * max(0.0, min(float(value), 100.0)) / 100)

    def check(self):
        self.parent.check()


# ------------------------------------------------------------------ settings

def read_conf(path=CONF):
    values = {}
    with contextlib.suppress(OSError):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    return values


def set_conf(key, value, path=CONF):
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    kept = [line for line in lines if line.split("=", 1)[0].strip() != key]
    temporary = path.with_suffix(".new")
    temporary.write_text("\n".join([*kept, f"{key}={value}"]) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def artwork_relay():
    return read_conf().get("ARTWORK_RELAY", ARTWORK_RELAY).strip()


def log_relay():
    """The relay that turns a sent log into an issue on the add-on's repository (LOG_RELAY in switch2.conf)."""
    return read_conf().get("LOG_RELAY", ARTWORK_RELAY).strip()


def scraper_settings():
    scraper.RELAY = artwork_relay()  # the relay also stands in for a ScreenScraper developer login
    return scraper.Settings(HOME / "scraper.conf", ES_CONFIG / "es_settings.cfg")


def batocera_value(key):
    """A system value from batocera.conf (switch2.<key>), or ""."""
    value = ""
    with contextlib.suppress(OSError):
        for line in BATOCERA_CONF.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith(f"switch2.{key}="):
                value = line.split("=", 1)[1].strip()
    return "" if value in ("auto", "default") else value


def set_batocera_value(key, value):
    """Sets switch2.<key> in batocera.conf ("" removes it), with Batocera's own tool when it is there."""
    tool = shutil.which("batocera-settings-set")
    if tool:
        subprocess.run([tool, f"switch2.{key}", value], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       check=False)
        return
    lines = BATOCERA_CONF.read_text(encoding="utf-8").splitlines() if BATOCERA_CONF.is_file() else []
    lines = [line for line in lines if not line.startswith(f"switch2.{key}=")] + ([f"switch2.{key}={value}"]
                                                                                 if value else [])
    temporary = BATOCERA_CONF.with_suffix(".switch2.new")
    temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(temporary, BATOCERA_CONF)


def default_build():
    """The system's emulator build: EmulationStation's Emulator choice, else the add-on's own default."""
    for build in (batocera_value("core"), batocera_value("eglantine_build")):
        if build in BUILDS:
            return build
    with contextlib.suppress(OSError):
        build = SELECTED.read_text().strip()
        if build in BUILDS:
            return build
    return "standard"


def set_default_build(build):
    """Makes build the system's Emulator choice in EmulationStation, and the add-on's default."""
    set_batocera_value("emulator", "lichii" if build in LICHII_GROUP else "eglantine")
    set_batocera_value("core", build)
    if batocera_value("eglantine_build"):
        set_batocera_value("eglantine_build", "")  # the older option would otherwise still win
    SELECTED.write_text(build + "\n", encoding="utf-8")


# Emulators added to the add-on after it was installed: Update everything downloads them once (it says so first),
# and lists them in offered-builds, so one deleted later doesn't come back. Keep in step with Update-Switch2.sh.
NEW_BUILDS = ("eden_nx2", "hortensia_pgo")  # Hortensia has no standard Linux build


def new_builds():
    """The new emulators the next Update everything would download."""
    installed = installed_builds()
    if not installed:
        return []
    try:
        offered = set((HOME / "offered-builds").read_text().split())
    except OSError:
        offered = set()
    return [build for build in NEW_BUILDS if build not in offered and build not in installed]


# ------------------------------------------------------------ build icons
ICON_SIZE = 28


def _icon_from_appimage(app, folder):
    """Extracts the AppImage's own icon (.DirIcon, following its links) into folder, without starting the emulator.
    Returns the file, or None."""
    root = folder / "squashfs-root"
    wanted = ".DirIcon"
    for _ in range(4):
        subprocess.run([str(app), "--appimage-extract", wanted], cwd=folder, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=60, check=False)
        path = root / wanted
        if path.is_symlink():
            target = os.path.normpath(os.path.join(os.path.dirname(wanted), os.readlink(path)))
            if target.startswith(".."):
                return None
            wanted = target.lstrip("/")
            continue
        return path if path.is_file() else None
    return None


def build_icon(build):
    """A small picture of the build's own icon for the build lists, taken from its AppImage and kept until the
    build is updated; Eglantine's or Lichii's icon if it can't be had."""
    folder = HOME / "assets/build-icons"
    app = HOME / f"{BUILD_FILES.get(build, build)}.AppImage"
    out = folder / f"{build}.png"
    try:
        if out.is_file() and (not app.is_file() or out.stat().st_mtime >= app.stat().st_mtime):
            return out
    except OSError:
        pass
    try:
        from PIL import Image
    except ImportError:
        return None
    sources = []
    with tempfile.TemporaryDirectory() as temp:
        if app.is_file():
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                found = _icon_from_appimage(app, Path(temp))
                if found:
                    sources.append(found)
        sources.append(HOME / "assets" / ("icon-lichii.png" if build in LICHII_GROUP else "icon-eglantine.png"))
        for source in sources:
            try:
                with Image.open(source) as image:
                    image = image.convert("RGBA")
                    image.thumbnail((ICON_SIZE, ICON_SIZE), Image.LANCZOS)
                    canvas = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
                    canvas.paste(image, ((ICON_SIZE - image.width) // 2, (ICON_SIZE - image.height) // 2), image)
                    folder.mkdir(parents=True, exist_ok=True)
                    canvas.save(out)
                    if source != sources[0] or not app.is_file():
                        # a stand-in: try the build's own icon again once it's installed or updated
                        os.utime(out, (0, 0))
                    return out
            except (OSError, ValueError):
                continue
    return None


def managed_by():
    """"BUA", "SBUA" or "BUA or SBUA" when the add-on was installed from that app, which then updates and
    uninstalls it; else "". install.sh writes it."""
    try:
        return (HOME / "managed-by").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def installed_builds():
    return [build for build, file in BUILD_FILES.items() if (HOME / f"{file}.AppImage").is_file()]


def auto_update():
    return read_conf(UPDATER_CONF).get("auto_update", "0") == "1"


# the projects whose builds the updater downloads, and what they are called in the windows
PROJECTS = {"eglantine": "Eglantine", "lichii": "Lichii", "orchid": "Orchid", "fritchii": "Fritchii",
            "pokedinner": "PokeDinner", "edennx2": "Eden NX2", "hortensia": "Hortensia"}


def build_channel(project):
    """stable or nightly for a project, as the updater reads it."""
    conf = read_conf(UPDATER_CONF)
    value = conf.get(f"channel_{project}", conf.get("channel", "nightly")).lower()
    return "stable" if value == "stable" else "nightly"


def set_build_channels(channels):
    for project, value in channels.items():
        set_conf(f"channel_{project}", value, UPDATER_CONF)


# --------------------------------------------------- emulator's own settings

def emulator_configs():
    """The qt-config.ini file of every installed build that has made one, each once; the default build's first."""
    builds = [default_build()] + installed_builds()
    found = [qt_config(build) for build in builds]
    found = [path for path in dict.fromkeys(found) if path.is_file()]
    return found or [qt_config(default_build())]


def _qt_ini():
    import importlib.util
    spec = importlib.util.spec_from_file_location("eglantine_settings", HOME / "eglantine-settings.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.QtIni


def emulator_value(section, key, default=""):
    """A setting as the emulator keeps it (Eden's config), or default."""
    found = _qt_ini()(str(emulator_configs()[0])).get(section, key)
    return found[0] if found else default


def set_emulator_values(values):
    """Writes {(section, key): value} into every emulator's own config, as if set in its window."""
    QtIni = _qt_ini()
    for path in emulator_configs():
        ini = QtIni(str(path))
        for (section, key), value in values.items():
            ini.set(section, key, value, "false")
        ini.save()


# --------------------------------------------------------------------- games

def all_games():
    """Every Switch 2 game in the ROM folder: .sw2 folders, and .nsp, .xci, .nup and .sw2 files."""
    if not ROMS.is_dir():
        return []
    return sorted(p for p in ROMS.iterdir() if not p.name.startswith(".") and p.name not in MEDIA_DIRS
                  and p.suffix.lower() in GAME_SUFFIXES)


def find_files(folder, pattern, depth=6):
    """Files under folder matching pattern, shallowest first, without walking too deep."""
    found = []
    base = len(folder.parts)
    for root, dirs, files in os.walk(folder):
        if len(Path(root).parts) - base >= depth:
            dirs[:] = []
        dirs.sort()
        found += [Path(root) / name for name in sorted(files) if fnmatch.fnmatch(name.lower(), pattern)]
    # the base game before updates
    return sorted(found, key=lambda p: ("updates" in [part.lower() for part in p.parts], len(p.parts)))


def read_nacp(path):
    """(English title, title ID) from a control.nacp, either may be ""."""
    try:
        data = path.read_bytes()[:0x4000]
    except OSError:
        return "", ""
    title = ""
    # 16 languages of 0x300 bytes each: a 0x200-byte name, then the publisher; American English first
    for language in range(16):
        raw = data[language * 0x300: language * 0x300 + 0x200].split(b"\0", 1)[0]
        text = raw.decode("utf-8", "replace").strip()
        if text:
            title = text
            break
    title_id = ""
    if len(data) >= 0x3080:
        number = struct.unpack_from("<Q", data, 0x3078)[0]  # the save data owner: the game's own ID
        title_id = f"{number:016X}" if number else ""
    return title, title_id


KID_AGE = 10  # rated for this age or younger: shown in EmulationStation's Kid mode
# NACP rating organisations: CERO, GRACGCRB, GSRMR, ESRB, ClassInd, USK, PEGI, PEGIPortugal, PEGIBBFC, Russian,
# ACB, OFLC, IARCGeneric; ESRB, PEGI and USK are asked first
RATINGS_FIRST = (3, 6, 5)


def age_rating(path):
    """The age the game is rated for, from its control.nacp, or None."""
    for nacp in find_files(path, "*.nacp")[:3] if path.is_dir() else ():
        try:
            data = nacp.read_bytes()[0x3040:0x3060]
        except OSError:
            continue
        if len(data) < 32:
            continue
        ages = [age if age < 128 else age - 256 for age in data]
        for number in (*RATINGS_FIRST, *range(32)):
            if 0 <= ages[number] <= 21:
                return ages[number]
    return None


def mark_kid_game(entry, path):
    """Sets the entry's kidgame from the game's age rating, unless the person set it themselves."""
    if entry.find("kidgame") is not None:
        return
    age = age_rating(path)
    if age is not None:
        ET.SubElement(entry, "kidgame").text = "true" if age <= KID_AGE else "false"


def read_npdm(path):
    """The program's title ID from exefs/main.npdm, or ""."""
    try:
        data = path.read_bytes()[:0x10000]
        if data[:4] != b"META":
            return ""
        offset = struct.unpack_from("<I", data, 0x70)[0]
        if data[offset:offset + 4] != b"ACI0":
            return ""
        number = struct.unpack_from("<Q", data, offset + 0x10)[0]
        return f"{number:016X}" if number else ""
    except (OSError, struct.error):
        return ""


def game_details(path):
    """(title, title ID) from the game's own files and name."""
    title = title_id = ""
    if path.is_dir():
        for nacp in find_files(path, "*.nacp")[:3]:
            title, title_id = read_nacp(nacp)
            if title or title_id:
                break
        if not title_id:
            for npdm in find_files(path, "main.npdm")[:3]:
                title_id = read_npdm(npdm)
                if title_id:
                    break
    if not title_id:
        match = re.search(r"\b(0[0-9A-Fa-f]{15})\b", path.name)
        title_id = match.group(1).upper() if match else ""
    if not title:
        title = " ".join(re.sub(r"\[[^\]]*\]|\([^)]*\)|\bv\d+(?:\.\d+)*\b", " ", path.stem)
                         .replace("_", " ").split()) or path.stem
    return title, title_id


def game_title(path):
    return game_details(path)[0]


def game_id(path):
    return game_details(path)[1]


# ---------------------------------------------------------- EmulationStation

_gamelist_depth = 0


@contextlib.contextmanager
def gamelist_lock():
    """One change to the game list at a time."""
    global _gamelist_depth
    if _gamelist_depth:
        _gamelist_depth += 1
        try:
            yield
        finally:
            _gamelist_depth -= 1
        return
    HOME.mkdir(parents=True, exist_ok=True)
    with open(HOME / ".gamelist.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _gamelist_depth = 1
        try:
            yield
        finally:
            _gamelist_depth = 0


def read_gamelist():
    path = ROMS / "gamelist.xml"
    try:
        return ET.parse(path).getroot() if path.is_file() and path.stat().st_size else ET.Element("gameList")
    except ET.ParseError:
        raise AddonError(f"{path} could not be read. Fix or remove it, then try again.") from None


def write_gamelist(root):
    path = ROMS / "gamelist.xml"
    ET.indent(root)
    temporary = path.with_name(f".gamelist.xml.{os.getpid()}.new")
    try:
        temporary.write_bytes(b'<?xml version="1.0"?>\n' + ET.tostring(root, encoding="utf-8") + b"\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def entry_for(root, path, title):
    key = f"./{path.name}"
    entry = next((g for g in root.findall("game") if g.findtext("path") == key), None)
    if entry is None:
        entry = ET.SubElement(root, "game")
        ET.SubElement(entry, "path").text = key
        ET.SubElement(entry, "name").text = title
    return entry


def games_without_artwork():
    """The games that have no picture or box yet."""
    try:
        root = ET.parse(ROMS / "gamelist.xml").getroot()
    except (OSError, ET.ParseError):
        return all_games()
    entries = {g.findtext("path"): g for g in root.findall("game")}
    found = []
    for path in all_games():
        entry = entries.get(f"./{path.name}")
        if entry is None:
            found.append(path)
        elif (entry.findtext("hidden") or "").lower() != "true" and not any(
                (entry.findtext(field) or "").strip() for field in ("image", "thumbnail", "boxart")):
            found.append(path)
    return found


def refresh_game_list():
    """Asks the running EmulationStation to reload its game lists."""
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open("http://127.0.0.1:1234/reloadgames", timeout=3):
            return True
    except OSError:
        return False


# ------------------------------------------------------------------- artwork

def mix_templates():
    """{name: folder}: the templates that come with the add-on, and any the user added to its mix folder."""
    return mix.templates(HOME / "mix")


def default_mix(settings=None):
    wanted = (settings or scraper_settings()).get("MIX", DEFAULT_MIX)
    templates = mix_templates()
    if wanted == "none" or not templates:
        return "none"
    return wanted if wanted in templates else (DEFAULT_MIX if DEFAULT_MIX in templates else next(iter(templates)))


def own_picture(stem):
    return next((p for p in sorted((ROMS / "images").glob(f"{glob.escape(stem)}-image.*"))), None)


def show_picture(entry, field, value):
    item = entry.find(field)
    if item is None:
        item = ET.SubElement(entry, field)
    item.text = value


def make_mix(entry, name):
    """Draws the combined picture for a game list entry from its artwork. Returns the gamelist path, or ''."""
    folder = mix_templates().get(name)
    if folder is None:
        return ""
    stem = Path(entry.findtext("path") or "game").stem
    pictures = {}
    box_fields = ("boxart", "thumbnail") if scraper_settings().get("BOX", "front") == "3d" else ("thumbnail",)
    for kind, field in (("fanart", "fanart"), ("screenshot", "image"), *(("box", f) for f in reversed(box_fields)),
                        ("logo", "marquee"), ("disc", "cartridge")):
        value = (entry.findtext(field) or "").strip()
        file = (ROMS / value).resolve() if value.startswith("./") else Path(value)
        if field == "image" and file.name.endswith("-mix.png"):
            file = own_picture(stem) or file
        if value and file.is_file() and not file.name.endswith("-mix.png"):
            pictures[kind] = file
    target = ROMS / "images" / f"{stem}-mix.png"
    try:
        made = mix.render(folder, pictures, target)
    except (OSError, ValueError, ImportError, ET.ParseError):
        made = False
    return f"./images/{target.name}" if made else ""


def current_artwork(path):
    """{gamelist field: file} for the artwork a game has now."""
    try:
        root = ET.parse(ROMS / "gamelist.xml").getroot()
    except (OSError, ET.ParseError):
        return {}
    entry = next((g for g in root.findall("game") if g.findtext("path") == f"./{path.name}"), None)
    found = {}
    for field in [slot[0] for slot in scraper.SLOTS] + ["mix"] if entry is not None else ():
        value = (entry.findtext(field) or "").strip()
        file = (ROMS / value).resolve() if value.startswith("./") else Path(value)
        if value and file.is_file():
            found[field] = str(file)
    return found


def own_artwork(path):
    """[(kind, file)]: pictures that came with a game folder (an icon or picture beside the game data)."""
    if not path.is_dir():
        return []
    found = []
    for pattern, kinds in (("icon_*.dat", ("box",)), ("*icon*.jpg", ("box",)), ("*icon*.png", ("box",))):
        for file in find_files(path, pattern, depth=4)[:1]:
            with contextlib.suppress(OSError):
                head = file.read_bytes()[:4]
                if head.startswith(b"\xff\xd8\xff") or head.startswith(b"\x89PNG"):
                    found += [(kind, file) for kind in kinds]
        if found:
            break
    return found


def scrape(games, report=None, title=None, choose=None):
    """Gets artwork and details for games. With choose(title, choices), the artwork is picked for each game.
    Returns (lines to show, {site: problem})."""
    report = report or Report()
    settings = scraper_settings()
    scraper.RELAY = artwork_relay()
    finder = scraper.Scraper(settings, report, HOME)
    templates, default = mix_templates(), default_mix(settings)
    mixes = [(name, mix.sample(folder)) for name, folder in sorted(templates.items(), key=lambda t: t[0] != default)]
    if not finder.sites:
        raise AddonError("No artwork site is ready to use. Open Settings > Artwork sites and logins first.")
    ROMS.mkdir(parents=True, exist_ok=True)
    lines = []
    for number, path in enumerate(games):
        # each game fills its slice of the bar: asking the sites 70%, the pictures and details the rest
        start, span = 100 * number / len(games), 100 / len(games)
        report.percent(start)
        own_title, title_id = game_details(path)
        name = title or own_title
        finder.report = Part(report, start, span * 0.7)
        found, sources = finder.look_up(name, title_id)
        finder.report = report
        report.percent(start + span * 0.7)
        report.message(f"{name}: saving the pictures and details")
        own = own_artwork(path)
        found["pictures"] += [{"site": "From the game", "kind": kind, "url": file.as_uri()} for kind, file in own]
        if not sources and own:
            sources = ["the game's own pictures"]
        if not sources:
            lines.append(f"{name}: not found" + ("" if title_id else " (no title ID found in the game)"))
            continue
        media = finder.media(found, ROMS, path.stem, name, choose, current_artwork(path) if choose else None,
                             mixes if choose else ())
        if media is None:
            lines.append(f"{name}: skipped")
            continue
        template = media.pop("_mix", None) if choose else default
        with gamelist_lock():
            root = read_gamelist()
            key = f"./{path.name}"
            entry = entry_for(root, path, name)
            for field, value in {**{f: found[f][0] for f in scraper.DETAILS if found.get(f)}, **media}.items():
                item = entry.find(field)
                if item is None:
                    item = ET.SubElement(entry, field)
                own_file = (item.text or "").startswith((f"{key}/", "./images/", "./videos/", "./manuals/"))
                # artwork the user chose elsewhere stays, unless they picked a new one here
                if field not in media or not item.text or own_file or choose:
                    item.text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value))
            mark_kid_game(entry, path)
            if template and template != "none":
                made = make_mix(entry, template)
                if made:
                    show_picture(entry, "mix", made)
                    show_picture(entry, "image", made)  # the combined picture is what EmulationStation shows
                    media["mix"] = made
            elif template == "none" and choose and entry.find("mix") is not None:
                entry.remove(entry.find("mix"))
                if (entry.findtext("image") or "").endswith("-mix.png"):
                    picture = own_picture(path.stem)
                    if picture is not None:
                        show_picture(entry, "image", f"./images/{picture.name}")
                    else:
                        entry.remove(entry.find("image"))
            write_gamelist(root)
        lines.append(f"{name}: {', '.join(sources)}" + (f" ({len(media)} pictures saved)" if media
                                                       else " (details only, no new pictures)"))
    return lines, {scraper.SITES[name]: problem for name, problem in finder.problems.items()}


def remake_mixes(name, report=None):
    """Draws every game's combined picture again with another template ("none" takes them away)."""
    report = report or Report()
    count = 0
    with gamelist_lock():
        root = read_gamelist()
        entries = [entry for entry in root.findall("game") if entry.find("mix") is not None]
        for number, entry in enumerate(entries):
            report.check()
            report.percent(100 * number / max(1, len(entries)))
            report.message(entry.findtext("name") or Path(entry.findtext("path") or "").stem)
            if name == "none":
                entry.remove(entry.find("mix"))
                picture = own_picture(Path(entry.findtext("path") or "").stem)
                if (entry.findtext("image") or "").endswith("-mix.png"):
                    if picture is not None:
                        show_picture(entry, "image", f"./images/{picture.name}")
                    elif entry.find("image") is not None:
                        entry.remove(entry.find("image"))
                count += 1
                continue
            made = make_mix(entry, name)
            if made:
                show_picture(entry, "mix", made)
                show_picture(entry, "image", made)
                count += 1
        write_gamelist(root)
    return count


# ---------------------------------------------------------- Switch 2 Apps
# A folder at the top of EmulationStation's Switch 2 list that opens the emulators' windows and Switch 2 Manager.
# Each entry is a small .switch2app file naming what switch2-launch.py opens. (Ported from Switch for Batocera.)
APPS_FOLDER = "Switch 2 Apps"
APP_ART = HOME / "assets/apps"
# (id, name, shown when one of these builds is installed, description). One entry per emulator; only an emulator's
# own Standard and PGO builds share one (switch2-open.sh asks which).
_WINDOW = "window: settings, controllers, keys and firmware."
APPS = (("eglantine", "Eglantine", ("standard", "pgo"), f"Opens Eglantine's {_WINDOW} Asks for Standard or PGO."),
        ("pokedinner", "PokeDinner", ("pokedinner",), f"Opens PokeDinner's {_WINDOW} An Eglantine fork."),
        ("orchid", "Orchid", ("orchid_standard", "orchid_pgo"),
         f"Opens Orchid's {_WINDOW} Asks for Standard or PGO. An Eglantine fork with AMD fixes."),
        ("eden_nx2", "Eden NX2", ("eden_nx2",), f"Opens Eden NX2's {_WINDOW} It has its own keys and a mod store."),
        ("lichii", "Lichii", ("lichii_standard", "lichii_pgo"),
         f"Opens Lichii's {_WINDOW} Asks for Standard or PGO."),
        ("fritchii", "Fritchii", ("fritchii",),
         f"Opens Fritchii's {_WINDOW} A Lichii fork with its own keys and saves."),
        ("hortensia", "Hortensia", ("hortensia_standard", "hortensia_pgo"),
         f"Opens Hortensia's {_WINDOW} Based on an older Lichii, with frameskip and a Pokopia fix."),
        ("manager", "Switch 2 Manager", None,
         "Updates, artwork for your games, a computer check, logs, shader caches and settings."))


def available_apps():
    """[(id, name)]: the entries this computer can have."""
    installed = set(installed_builds())
    return [(ident, name) for ident, name, builds, _ in APPS if builds is None or installed & set(builds)]


def hidden_apps():
    return {x.strip() for x in read_conf().get("es_apps_hidden", "").split(",") if x.strip()}


def _set_fields(node, fields):
    for key, value in fields.items():
        child = node.find(key)
        if child is None:
            child = ET.SubElement(node, key)
        child.text = value


def update_es_apps(remove=False):
    """Makes the Switch 2 Apps entries and their lines in gamelist.xml (only those for ./Switch 2 Apps/ are touched).
    Returns True when something changed."""
    if not ROMS.is_dir():
        return False
    folder, changed = ROMS / APPS_FOLDER, False
    hidden = hidden_apps()
    shown = [] if remove else [app for app in available_apps() if app[0] not in hidden]
    files = {f"{name}.switch2app": ident for ident, name in shown}
    if files:
        folder.mkdir(exist_ok=True)
    if folder.is_dir():
        for old in folder.glob("*.switch2app"):
            if old.name not in files:
                old.unlink()
                changed = True
        for name, ident in files.items():
            if not (folder / name).is_file() or (folder / name).read_text(errors="replace").strip() != ident:
                (folder / name).write_text(ident + "\n", encoding="utf-8")
                changed = True
        if not files:
            with contextlib.suppress(OSError):  # something else is in it: leave it
                folder.rmdir()
    if not files and not (ROMS / "gamelist.xml").is_file():
        return changed
    with gamelist_lock():
        root = read_gamelist()
        before = ET.tostring(root)
        prefix = f"./{APPS_FOLDER}"
        for node in root.findall("game"):
            path = node.findtext("path") or ""
            if path.startswith(prefix + "/") and path.endswith(".switch2app") and path[len(prefix) + 1:] not in files:
                root.remove(node)
        descriptions = {ident: text for ident, _, _, text in APPS}
        for ident, name in shown:
            path = f"{prefix}/{name}.switch2app"
            node = next((g for g in root.findall("game") if g.findtext("path") == path), None)
            if node is None:
                node = ET.SubElement(root, "game")
            box, title = APP_ART / f"{ident}-box.png", APP_ART / f"{ident}-logo.png"
            _set_fields(node, {"path": path, "name": name, "desc": descriptions[ident], "image": str(box),
                               "thumbnail": str(box), "marquee": str(title), "developer": "Switch 2 for Batocera",
                               "genre": "Application"})
        node = next((f for f in root.findall("folder") if f.findtext("path") == prefix), None)
        if files:
            if node is None:
                node = ET.SubElement(root, "folder")
            # the leading space sorts the folder above the games
            _set_fields(node, {"path": prefix, "name": f" {APPS_FOLDER}",
                               "desc": "The emulators' windows and Switch 2 Manager.",
                               "image": str(APP_ART / "manager-box.png")})
        elif node is not None:
            root.remove(node)
        if ET.tostring(root) != before:
            write_gamelist(root)
            changed = True
    return changed


# -------------------------------------------------------------- theme art

THEME_ART = HOME / "theme-art"  # the pictures made for each theme; the themes link to them
ROOT = Path(os.environ.get("SWITCH2_ROOT", "/"))


def theme_folders():
    """{folder: name} for every installed EmulationStation theme."""
    found = {}
    for parent in (ROOT / "usr/share/emulationstation/themes", USERDATA / "themes", ES_CONFIG / "themes"):
        if parent.is_dir():
            for theme in sorted(parent.iterdir()):
                if theme.is_dir() and not theme.name.startswith("."):
                    found[theme.resolve()] = theme.name
    return found


def add_theme_art(report=None):
    """Adds Switch 2 artwork to every installed theme where it has art for the Switch (or Wii U, Wii,
    GameCube, N64) and none for Switch 2. Returns {theme: files added}."""
    import switch2_themes
    art, results = switch2_themes.Art(HOME), {}
    themes = theme_folders()
    for number, (theme, name) in enumerate(themes.items()):
        if report:
            report.check()
            report.percent(100 * number / max(1, len(themes)))
            report.message(f"Adding Switch 2 artwork to {name}")
        try:
            results[name] = switch2_themes.install(theme, art, THEME_ART / name)
        except (OSError, ValueError) as error:
            print(f"{name}: {error}", file=sys.stderr)
    return results


def remove_theme_art():
    import switch2_themes
    for theme, name in theme_folders().items():
        with contextlib.suppress(OSError, ValueError):
            switch2_themes.uninstall(theme, THEME_ART / name)
    shutil.rmtree(THEME_ART, ignore_errors=True)


# ------------------------------------------------------------ shader caches

# the graphics drivers' own caches, shared with every other program and emulator
DRIVER_CACHES = ("mesa_shader_cache", "mesa_shader_cache_db", "nvidia", "radv_builtin_shaders")


def folder_size(path):
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            with contextlib.suppress(OSError):
                total += (Path(root) / name).lstat().st_size
    return total


def shader_caches():
    """Every emulator's shader cache: {title ID: [folders]}, and "" for the shared files (all games)."""
    found = {}
    for name in all_data_folders():
        for base in (CACHE_ROOT / name / "shader", DATA_ROOT / name / "shader"):
            if not base.is_dir():
                continue
            for item in base.iterdir():
                key = item.name.lower() if item.is_dir() and re.fullmatch(r"[0-9a-fA-F]{16}", item.name) else ""
                found.setdefault(key, []).append(item)
    return found


def clear_shader_caches(title_ids=None, driver=False, report=None):
    """Deletes the shader caches of these games (None: all), and the drivers' caches too if asked. They are
    rebuilt as the games are played. Returns the bytes freed."""
    report = report or Report()
    freed = 0
    chosen = [(key, paths) for key, paths in shader_caches().items()
              if title_ids is None or key in {t.lower() for t in title_ids}]
    steps = len(chosen) + (1 if driver else 0)
    for number, (key, paths) in enumerate(chosen):
        report.percent(100 * number / max(1, steps))
        report.message(f"Deleting {'the shared files' if key == '' else key.upper()}")
        for path in paths:
            freed += folder_size(path) if path.is_dir() else path.lstat().st_size
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path, ignore_errors=True)
            else:
                with contextlib.suppress(OSError):
                    path.unlink()
    if driver:
        report.percent(100 * len(chosen) / max(1, steps))
        report.message("Deleting the graphics driver's caches")
        for name in DRIVER_CACHES:
            path = CACHE_ROOT / name
            if path.is_dir():
                freed += folder_size(path)
                shutil.rmtree(path, ignore_errors=True)
    return freed


# ------------------------------------------------- updates and DLC, not installed

CONTENT_SUFFIXES = (".nsp", ".nsz", ".xci", ".xcz")  # what the emulators look for in a content folder


def content_kind(path):
    """"updates" or "dlc" for an update or DLC file in the games folder, or "" for a game: by the [title ID] in its
    name (an update's ends in 800, a DLC's has an odd fourth digit from the end), else by the folder it is in."""
    found = re.search(r"\[([0-9A-Fa-f]{16})\]", path.name)
    if found:
        if found.group(1).endswith("800"):
            return "updates"
        if int(found.group(1)[-4], 16) % 2:
            return "dlc"
    folders = {part.lower() for part in path.relative_to(ROMS).parts[:-1]}
    return "updates" if folders & {"update", "updates"} else "dlc" if folders & {"dlc", "dlcs"} else ""


def content_files(kind):
    """The files in the content folder's updates or dlc folder."""
    return [Path(root) / name for root, _, files in os.walk(CONTENT / kind) for name in files
            if name.lower().endswith(CONTENT_SUFFIXES) and not name.startswith(".")]


def misplaced_content():
    """The update and DLC files still in the games folder. Extracted games (.sw2) have an updates folder of their
    own and are left out."""
    found = []
    for root, dirs, files in os.walk(ROMS):
        dirs[:] = sorted(d for d in dirs if not d.lower().endswith(".sw2") and not d.startswith("."))
        found += [Path(root) / name for name in sorted(files) if name.lower().endswith(CONTENT_SUFFIXES)
                  and not name.startswith(".") and content_kind(Path(root) / name)]
    return found


CONTENT_INFO = """NINTENDO SWITCH 2 UPDATES AND DLC
=================================

Put your files here:

  updates/   game updates
  dlc/       DLC

File types: .nsp  .nsz  .xci  .xcz
Folders inside updates/ and dlc/ are fine, for example one for each game.

HOW IT WORKS
- Every Switch 2 emulator reads the files from here when a game starts.
  There is nothing to install, and one copy works for all of them.
- Leave the files here. If you delete one, the game loses that update or DLC.
- Games don't go here. They go in /userdata/roms/switch2

TURNING IT ON OR OFF (it is on by default)
- Switch 2 Manager > Settings > Updates and DLC
- or UPDATES AND DLC in EmulationStation, for all Switch 2 games or one game

UPDATES OR DLC STILL IN YOUR GAMES FOLDER?
- Switch 2 Manager > Settings > Updates and DLC > Move them

Use only files dumped from games you own.
"""


def write_content_info(refresh=False):
    """info.txt in the content folder; an update of the add-on refreshes it."""
    path = CONTENT / "info.txt"
    with contextlib.suppress(OSError):
        if refresh or not path.exists():
            path.write_text(CONTENT_INFO, encoding="utf-8")


def make_content_folders():
    """Makes updates/ and dlc/, and moves over what is in the folder first used for them. Only renames, never over
    another file: what can't be moved stays there, and eglantine-settings.py keeps reading it."""
    with contextlib.suppress(OSError):
        for kind in ("updates", "dlc"):
            (CONTENT / kind).mkdir(parents=True, exist_ok=True)
    write_content_info()
    if not OLD_CONTENT.is_dir() or OLD_CONTENT.resolve() == CONTENT.resolve():
        return
    for root, _, files in os.walk(OLD_CONTENT, topdown=False):
        for name in files:
            source = Path(root) / name
            target = CONTENT / source.relative_to(OLD_CONTENT)
            with contextlib.suppress(OSError):
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    source.rename(target)
        with contextlib.suppress(OSError):  # only when empty
            os.rmdir(root)


def move_content(files, report=None):
    """Moves files from the games folder to updates/ or dlc/, never over another. Returns (moved, names left)."""
    report = report or Report()
    make_content_folders()
    moved, left = 0, []
    for number, path in enumerate(files):
        report.check()
        report.percent(100 * number / max(1, len(files)))
        report.message(path.name)
        target = CONTENT / content_kind(path) / path.name
        if target.exists():
            left.append(path.name)
            continue
        try:
            shutil.move(path, target)
            moved += 1
        except OSError:
            left.append(path.name)
        folder = path.parent
        while folder != ROMS:  # the folders this emptied
            try:
                folder.rmdir()
            except OSError:
                break
            folder = folder.parent
    return moved, left


def external_content():
    """Whether updates and DLC in the games folder are used for all games (ES system setting; on by default)."""
    return batocera_value("eglantine_external_content") != "off"


def set_external_content(on):
    set_batocera_value("eglantine_external_content", "on" if on else "off")


# ------------------------------------------------------- emulator bug reports

def bug_reports():
    """The emulators' own bug reports (Lichii's Help > Report a Bug, Ctrl+F12), newest first: [(path, emulator)]."""
    found = []
    names = {"lichii": "Lichii", "eden": "Lichii", "fritchii": "Fritchii", "hortensia": "Hortensia",
             "eden-nx2": "Eden NX2", "eglantine": "Eglantine", "orchid": "Orchid"}
    for family in all_data_folders():
        emulator = names.get(family, "Lichii")
        folder = DATA_ROOT / family / "log/bug-reports"
        found += [(path, emulator) for path in folder.glob("*.zip")] if folder.is_dir() else []
    return sorted(found, key=lambda item: item[0].stat().st_mtime, reverse=True)


# where each emulator takes reports about problems inside a game
EMULATOR_ISSUES = {"Eglantine": "https://github.com/Eglantine-Community/Eglantine/issues",
                   "Lichii": "https://github.com/zortos293/Lichii/issues",
                   "Orchid": "https://github.com/ishtiaq156/Orchid/issues",
                   "Fritchii": "https://github.com/Frizti/Fritchii/issues",
                   "Eden NX2": "https://github.com/eden-nx2/eden-nx2/issues",
                   "Hortensia": "https://github.com/justr4mzi/hortensia/issues"}


# --------------------------------------------------------------------- saves

SAVES = USERDATA / "saves/switch2"


def save_family(build):
    """The folder in /userdata/saves/switch2 a build's saves are kept in: Fritchii's own, and one that every other
    build shares (they all keep Eden's save format), so a game's saves follow it from one emulator to another."""
    return "fritchii" if "fritchii" in (build or "") else "eden"


def emulator_save_dir(folder):
    """The emulator's own save folder: nand/user/save in its data folder, or in the NAND folder set in its
    window (qt-config.ini, Data Storage)."""
    data = DATA_ROOT / folder
    config = CONFIG_ROOT / folder / "qt-config.ini"
    nand = data / "nand"
    with contextlib.suppress(OSError):
        section = ""
        for line in config.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("["):
                section = line
            elif section == "[Data%20Storage]" and line.startswith("nand_directory="):
                value = line.split("=", 1)[1].strip().strip('"')
                if value.startswith("/"):
                    nand = Path(value.rstrip("/"))
    return nand / "user/save"


def merge_into(source, target, kept):
    """Moves everything in source into target. Where target already has a file of the same name, target's stays
    and source's goes to kept, so nothing is lost."""
    target.mkdir(parents=True, exist_ok=True)
    for item in sorted(source.iterdir()):
        destination = target / item.name
        if not destination.exists() and not destination.is_symlink():
            shutil.move(str(item), str(destination))
        elif item.is_dir() and not item.is_symlink() and destination.is_dir():
            merge_into(item, destination, kept / item.name)
        else:
            kept.mkdir(parents=True, exist_ok=True)
            shutil.move(str(item), str(kept / item.name))
    source.rmdir()


def link_saves(build=""):
    """Keeps the emulator's saves in /userdata/saves/switch2/<eden|fritchii>: its own save folder becomes a link
    there, and saves already in it are moved over first. Returns what was done, for the log."""
    family = save_family(build)
    own, target = emulator_save_dir(data_folder(build or "standard")), SAVES / family
    target.mkdir(parents=True, exist_ok=True)
    if own.is_symlink():
        if own.resolve() == target.resolve():
            return f"saves: {target}"
        # a link the person made themselves (another drive, say) stays as it is
        return f"saves: kept the emulator's own link {own} -> {os.readlink(own)}"
    if own.is_dir():
        # beside the save folder, not in it, so the emulator never sees them
        kept = SAVES / f"{family}-kept-{time.strftime('%Y%m%d-%H%M%S')}"
        was_there = kept.exists()
        merge_into(own, target, kept)
        note = f"saves: moved to {target}" + (f" (where both had the same save, the emulator's copy is kept in {kept})"
                                               if kept.exists() and not was_there else "")
    else:
        note = f"saves: {target}"
    own.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(target, own)
    return note


# ---------------------------------------------------------------------- logs

KEY_FILES = ("prod.keys", "title.keys", "console.keys", "dev.keys")


def _private_words():
    """[(text, label, whole words only)]: this computer's own logins, console keys and emulator user names."""
    words = []
    settings = scraper_settings()
    for key in ("SS_DEVID", "SS_DEVPASSWORD", "SS_USER", "SS_PASSWORD", "IGDB_ID", "IGDB_SECRET", "TGDB_KEY",
                "SGDB_KEY", "RAWG_KEY", "GB_KEY", "MOBY_KEY"):
        value = settings.get(key)
        if value and len(value) >= 3:
            words.append((value, "[hidden]", key == "SS_USER"))
    folders = [DATA_ROOT / name for name in all_data_folders()]
    for folder in [data / "keys" for data in folders] + [USERDATA / "bios/switch2/keys", USERDATA / "bios/switch"]:
        for name in KEY_FILES:
            with contextlib.suppress(OSError):
                for value in re.findall(r"=\s*([0-9A-Fa-f]{16,})", (folder / name).read_text(errors="replace")):
                    if len(set(value)) > 2:  # not a placeholder such as 0000...
                        words.append((value, "[key]", False))
    with contextlib.suppress(ImportError, OSError):
        import switch2_profiles
        for path in [SAVES / "eden-profile/profiles.dat"] + [
                data / "nand" / switch2_profiles.AVATARS / "profiles.dat" for data in folders]:
            for _, record in switch2_profiles.read_users(path):
                name = record[40:72].split(b"\0")[0].decode("utf-8", "replace").strip()
                if len(name) >= 3 and name.lower() != "eden" and not name.startswith("Older saves"):
                    words.append((name, "[user]", True))
    return sorted(set(words), key=lambda word: -len(word[0]))


def _hide_ip(match):
    """An IP address, but not a version number (v1.2.3.4, version 2.0.5.0)."""
    ip, before = match.group(0), match.string[max(0, match.start() - 12):match.start()]
    if ip == "127.0.0.1" or ip.startswith("0.") or any(int(part) > 255 for part in ip.split(".")) \
            or re.search(r"(?i)(?:(?<![a-z])v|(?<![a-z])ver(?:sion)?\W{0,3}|firmware\W{0,3})$", before):
        return ip
    return "[address]"


def _hide_ipv6(match):
    import ipaddress
    try:
        return match.group(0) if ipaddress.IPv6Address(match.group(0)).is_loopback else "[address]"
    except ValueError:
        return match.group(0)  # a time, or something else with colons


def _hide_hex(match):
    """32 or more hex digits can be a console key. A 40-digit one is a program's commit."""
    return match.group(0) if len(match.group(0)) == 40 else "[key]"


def hide_private(text, words=None):
    """Blanks logins, console keys and other personal details, as a sent log becomes a public issue."""
    for word, label, whole in _private_words() if words is None else words:
        pattern = re.escape(word)
        text = re.sub(rf"(?<!\w){pattern}(?!\w)" if whole else pattern, lambda _, label=label: label, text, flags=re.I)
    text = re.sub(r"github_pat_\w+|gh[opsu]_\w{20,}", "[hidden]", text)
    # an NCA file is named after its 32-digit ID, which is no key
    text = re.sub(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{32,}(?![0-9A-Fa-f])(?!(?:\.cnmt)?\.nca)", _hide_hex, text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email]", text)
    text = re.sub(r"(?<![\w:.-])(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}(?![\w:-])", "[address]", text)
    text = re.sub(r"(?<![\w:])[0-9a-fA-F:]{6,39}(?![\w:])", _hide_ipv6, text)
    text = re.sub(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\.?\d)", _hide_ip, text)
    text = re.sub(r"(/home/)[^/\s\"']+", r"\1[user]", text)
    text = re.sub(r"(?i)((?:token|password|passwd|secret|api_?key|authorization)[\"']?\s*[=:]\s*)[^\n]+",
                  r"\1[hidden]", text)
    return re.sub(r"(?i)(key[\"']?\s*[=:]\s*)(?!\[)\S+", r"\1[hidden]", text)


def tail(path, limit):
    with open(path, "rb") as file:
        file.seek(max(0, path.stat().st_size - limit))
        text = file.read().decode("utf-8", "replace")
    return text if path.stat().st_size <= limit else "[earlier lines left out]\n" + text.split("\n", 1)[-1]


def log_report(check_text=""):
    """What a sent log holds: {"system": text, "logs": [{"name", "text"}]}, with private details blanked."""
    lines = []
    with contextlib.suppress(OSError):
        lines.append("Batocera " + Path("/usr/share/batocera/batocera.version").read_text().strip())
    with contextlib.suppress(OSError):
        model = re.search(r"model name\s*:\s*(.+)", Path("/proc/cpuinfo").read_text())
        if model:
            lines.append("CPU " + model.group(1).strip())
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        graphics = subprocess.run(["lspci", "-mm"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                  timeout=10).stdout
        lines += ["Graphics " + line.split('" "', 2)[-1].strip('"') for line in graphics.splitlines()
                  if '"VGA' in line or '"3D' in line or '"Display' in line]
    with contextlib.suppress(OSError):
        lines.append("Switch 2 for Batocera " + " ".join((HOME / "addon-version").read_text().split()[:2]))
    lines.append(f"Default emulator: {BUILDS.get(default_build(), default_build())}")
    with contextlib.suppress(OSError, ValueError, AttributeError):
        builds = json.loads((HOME / "update-info.json").read_text()).get("builds", {})
        lines += [f"{BUILDS.get(build, build)}: {info.get('tag', '?')}" for build, info in builds.items()
                  if build in installed_builds()]
    if check_text:
        lines += ["", re.sub(r"\x1b\[[0-9;]*m", "", check_text).strip()]
    words = _private_words()
    logs = []
    for name, limit in (("switch2-launch.log", 30000), ("es_launch_stderr.log", 6000),
                        ("es_launch_stdout.log", 6000)):
        with contextlib.suppress(OSError):
            if (LOGS / name).is_file():
                logs.append({"name": name, "text": hide_private(tail(LOGS / name, limit), words)})
    with contextlib.suppress(OSError):
        if (HOME / "update.log").is_file():
            logs.append({"name": "update.log", "text": hide_private(tail(HOME / "update.log", 6000), words)})
    return {"system": hide_private("\n".join(lines), words), "logs": logs}


def log_message(summary, what, report):
    """Exactly what is sent, private details blanked in the title too; the window shows this same data."""
    words = _private_words()
    return {"summary": hide_private(summary.strip(), words)[:80], "what": hide_private(what.strip(), words)[:2000],
            **report}


LOG_HEADERS = {"X-Switch2-Batocera": "log-1", "User-Agent": "switch2bato"}


def log_ready(timeout=15):
    """Whether the relay takes logs now. Asked before anything is typed, so nobody writes a report that can't be
    sent. Raises AddonError without a connection."""
    relay = log_relay()
    if not relay.startswith("https://"):
        return False
    request = urllib.request.Request(relay.rstrip("/") + "/switch2/ready", headers=LOG_HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(4096)).get("ready") is True
    except urllib.error.HTTPError:
        return False
    except (ValueError, AttributeError):
        return False  # a relay without this question answers with plain text
    except OSError:
        raise AddonError("Can't reach the internet. Check the connection and try again.") from None


def send_log(data):
    """Sends log_message()'s data to the relay, which makes it an issue on the add-on's repository. Returns
    (number, address)."""
    relay = log_relay()
    if not relay.startswith("https://"):
        raise AddonError("Sending logs is not set up yet.")
    request = urllib.request.Request(relay, data=json.dumps(data).encode(), method="POST", headers={
        **LOG_HEADERS, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as error:
        try:
            message = json.load(error).get("error")
        except (ValueError, OSError, AttributeError):
            message = None
        raise AddonError(message or f"The log was not taken (error {error.code}).") from None
    except (OSError, ValueError):
        raise AddonError("The log could not be sent. Check the internet connection.") from None
    return answer.get("number"), answer.get("url", "")


# ---------------------------------------------------------------------- main

def main(arguments):
    command = arguments[0] if arguments else ""
    if command == "theme-art":
        if arguments[1:2] == ["--remove"]:
            remove_theme_art()
            return 0
        for name, count in add_theme_art().items():
            print(f"{name}: {count} files added" if count else f"{name}: nothing to add")
        return 0
    if command == "es-apps":
        try:
            if update_es_apps(remove=arguments[1:2] == ["--remove"]):
                refresh_game_list()
        except (AddonError, OSError) as error:
            print(f"Switch 2 Apps: {error}", file=sys.stderr)
            return 1
        return 0
    if command == "content-folders":
        make_content_folders()
        write_content_info(refresh=True)
        return 0 if (CONTENT / "updates").is_dir() and (CONTENT / "dlc").is_dir() else 1
    if command == "sbua":  # check | take-over <applications folder>
        import switch2_sbua
        if arguments[1:2] != ["take-over"]:
            return 0 if switch2_sbua.installed() else 1
        if switch2_sbua.installed():
            try:
                for line in switch2_sbua.import_data():
                    print(line)
            except (AddonError, OSError) as error:
                # nothing is removed until its data is safe with the emulators here
                print(f"SBUA's Switch 2 data couldn't be copied: {error}")
                return 1
            if switch2_sbua.convert_conf():
                print("batocera.conf: emulator choices changed to this add-on's names (a backup is kept)")
            switch2_sbua.remove(Path(arguments[2] if len(arguments) > 2 else "/usr/share/applications"))
            print("SBUA's Switch 2 program files removed; its own copies of your data are kept")
        return 0
    if command == "new-builds":
        for build in new_builds():
            print(f"  - {BUILDS[build]}")
        return 0
    if command == "misplaced-content":
        for path in misplaced_content():
            print(path)
        return 0
    if command == "link-saves":
        for build in arguments[1:] or [b for b in installed_builds() or ["standard"] if not needs_import(b)]:
            try:
                print(link_saves(build))
            except OSError as error:
                print(f"saves: could not link ({error})", file=sys.stderr)
                return 1
        import switch2_profiles
        try:
            for line in switch2_profiles.share_profiles(arguments[1] if len(arguments) > 1 else ""):
                print(line)
        except (AddonError, OSError) as error:
            print(f"profiles: could not be shared ({error})", file=sys.stderr)
        return 0
    if command == "clear-shaders":
        rest = arguments[1:]
        driver = "--driver" in rest
        ids = [a for a in rest if not a.startswith("--")]
        freed = clear_shader_caches(ids or None, driver)
        print(f"freed {freed / 1048576:.0f} MB")
        return 0
    if command == "first-start":
        # first-start <build> check|copy|fresh|auto: check exits 0 when the build would ask; auto copies if so
        build, how = (arguments + ["", ""])[1:3]
        if not needs_import(build):
            return 1 if how == "check" else 0
        if how == "check":
            return 0
        try:
            print(import_eden_data(build, "copy" if how == "auto" else how))
        except (AddonError, OSError) as error:
            print(f"Eden's data not imported: {error}; the emulator will ask itself", file=sys.stderr)
            return 2
        return 0
    if command == "build-icons":
        # one line per build: its icon file, or nothing
        for build in arguments[1:]:
            print(build_icon(build) or "")
        return 0
    if command in ("qt-config", "data-folder"):
        build = arguments[1] if len(arguments) > 1 else default_build()
        print(qt_config(build) if command == "qt-config" else data_folder(build))
        return 0
    if command == "games":
        for path in all_games():
            title, title_id = game_details(path)
            print(f"{title_id or '(no title ID)':16}  {title}  [{path.name}]")
    elif command == "unscraped":
        print(len(games_without_artwork()))
    elif command == "scrape":
        games = [Path(a).resolve() for a in arguments[1:]] or games_without_artwork()
        if not games:
            print("Every game has artwork.")
            return 0
        try:
            lines, problems = scrape(games)
        except AddonError as error:
            print(error, file=sys.stderr)
            return 1
        print("\n".join(lines))
        for site, problem in problems.items():
            print(f"{site}: {problem}", file=sys.stderr)
        refresh_game_list()
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
