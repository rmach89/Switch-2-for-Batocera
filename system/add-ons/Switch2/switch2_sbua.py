# SPDX-License-Identifier: GPL-2.0-or-later
"""Takes over from SBUA's Switch 2 add-on ("Eglantine (Switch 2)", github.com/KevoBato/sbua). Both use the same
EmulationStation system and F1 shortcut names, so only one can be installed. Run by the installer:

  import_data()    copies its keys, firmware, saves, emulator settings and installed updates to where this add-on's
                   emulators look, only where they have none of their own. SBUA's copies stay where they are.
  convert_conf()   its emulator choices in batocera.conf become this add-on's builds
  remove()         removes its program files (emulators, launchers, shortcuts, boot line)
"""

from __future__ import annotations

import contextlib
import re
import shutil
import subprocess

import switch2

SYSTEM = switch2.USERDATA / "system"
ADDON = SYSTEM / "add-ons/eglantine"
BIOS = switch2.USERDATA / "bios/switch2"
STORAGE = ("nand", "sdmc", "load", "dump", "tas")


def installed():
    return (ADDON / "eglantine_config.py").is_file() or (ADDON / "eglantine-launch.sh").is_file()


def _copy(source, target):
    """Copies a folder's content, never over a file that is there. Links stay links."""
    target.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(["cp", "-a", "-n", f"{source}/.", f"{target}/"], capture_output=True, text=True)
    if result.returncode != 0 and result.stderr.strip():
        raise switch2.AddonError(f"copying {source} failed: {result.stderr.strip()[-200:]}")


def _settings(source, target, data):
    """SBUA's settings for an emulator, without its folders: those go back to the emulator's own."""
    _copy(source, target)
    ini = target / "qt-config.ini"
    with contextlib.suppress(OSError):
        lines = [line for line in ini.read_text(errors="replace").splitlines()
                 if not re.match(r"(nand|sdmc|load|dump|tas|save)_directory(\\default)?=", line)]
        text = "\n".join(lines) + "\n"
        ini.write_text(re.sub(re.escape(str(switch2.SAVES / target.name)) + r'(?=[/"\s]|$)',
                              lambda _: str(data), text, flags=re.M))


def import_data():
    """Returns what was done, a line each."""
    done = []
    saves = switch2.SAVES / "user/save"
    if switch2._has_files(saves):
        _copy(saves, switch2.SAVES / "eden")
        done.append(f"saves copied to {switch2.SAVES / 'eden'}")
    for name in ("eglantine", "lichii"):
        config, data = switch2.CONFIG_ROOT / name, switch2.DATA_ROOT / name
        old_config, old_data = SYSTEM / "configs" / name, switch2.SAVES / name
        got = []
        if not switch2._has_files(config) and switch2._has_files(old_config):
            # never used with this add-on: SBUA's settings and data are the ones to go on with
            size = switch2.folder_size(old_data) if old_data.is_dir() else 0
            if size > shutil.disk_usage(switch2.USERDATA).free - (1 << 30):
                done.append(f"{name}: not enough free space for its {size >> 20} MB of data; it stays in {old_data}")
            else:
                for folder in STORAGE:
                    if (old_data / folder).is_dir():
                        _copy(old_data / folder, data / folder)
            _settings(old_config, config, data)
            got.append("settings and data")
        if not switch2._has_files(data / "keys") and switch2._has_files(BIOS / "keys"):
            _copy(BIOS / "keys", data / "keys")
            got.append("keys")
        firmware = data / "nand/system"
        if not (firmware.is_symlink() and firmware.exists()) and switch2._has_files(BIOS / "nand-system") \
                and not switch2._has_files(firmware / "Contents/registered"):
            _copy(BIOS / "nand-system", firmware)
            got.append("firmware")
        if got:
            done.append(f"{switch2.BUILDS.get(name, name.capitalize())}: {', '.join(got)} copied")
    return done


def convert_conf():
    conf = SYSTEM / "batocera.conf"
    try:
        text = conf.read_text(encoding="utf-8", errors="surrogateescape")
    except OSError:
        return False
    key = r'^(switch2(?:\[[^\n]*?\])?\.)'
    new = re.sub(key + r"core=eglantine[ \t]*$", r"\1core=standard", text, flags=re.M)
    new = re.sub(key + r"core=lichii[ \t]*$", r"\1core=lichii_standard", new, flags=re.M)
    new = re.sub(key + r"eglantine_controllers=emulator[ \t]*$", r"\1switch2_controllers=emulator", new, flags=re.M)
    if new == text:
        return False
    shutil.copy2(conf, conf.with_name("batocera.conf.switch2-sbua-bak"))
    temporary = conf.with_name("batocera.conf.switch2-tmp")
    temporary.write_text(new, encoding="utf-8", errors="surrogateescape")
    shutil.copystat(conf, temporary)
    temporary.replace(conf)
    return True


def remove(shortcuts):
    """shortcuts: /usr/share/applications."""
    subprocess.run(["pkill", "-f", f"{ADDON}/"], check=False, stderr=subprocess.DEVNULL)
    boot = SYSTEM / "custom.sh"
    with contextlib.suppress(OSError):
        lines = boot.read_text(errors="surrogateescape").splitlines(keepends=True)
        kept = [line for line in lines if "/add-ons/eglantine/restore-desktop.sh" not in line]
        if kept != lines:
            boot.write_text("".join(kept), errors="surrogateescape")
    for name in ("eglantine", "lichii", "orchid"):
        path = shortcuts / f"switch2-{name}.desktop"
        with contextlib.suppress(OSError):
            if path.is_file() and not path.is_symlink():
                path.unlink()
    for folder in SYSTEM.glob(".local/lib/python3*/site-packages/batocera_launch_eglantine*"):
        shutil.rmtree(folder, ignore_errors=True)
    # its note about where games and keys go; the installer writes this add-on's
    note = switch2.ROMS / "_info.txt"
    with contextlib.suppress(OSError):
        if "/userdata/bios/switch2" in note.read_text(errors="replace"):
            note.unlink()
    shutil.rmtree(ADDON, ignore_errors=True)
