# SPDX-License-Identifier: GPL-2.0-or-later
"""One user profile for every emulator that shares /userdata/saves/switch2/eden.

The emulators file a game's saves under the user's ID: user/save/0000000000000000/<user ID>/<title ID>. Each of
them makes a user with a random ID on its first start, so with only the save folder shared, one emulator doesn't
find another's saves, and Eden NX2 warns about "save directories with no attached profile". So the folder with the
user list (nand/system/save/8000000000000010/su/avators) becomes a link to one shared folder too.

The first time, the user lists are brought together. The user with the newest save is kept as the user. The other
emulators' only users are the same person: their saves move to that user, and where both have a save for a game the
newest is the one used, and the other stays under its own user, which is then kept in the list. Users of an emulator
with several users stay separate. Nothing is deleted, and the save folder is copied first when saves have to move.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import time
from pathlib import Path

import switch2

USERS = "0000000000000000"
AVATARS = "system/save/8000000000000010/su/avators"
HEADER, RECORD, SLOTS = 0x10, 0xC8, 8
SIZE = HEADER + RECORD * SLOTS


def read_users(path):
    """[(ID as in the save folder's name, 0xC8-byte record)] of a profiles.dat."""
    try:
        data = path.read_bytes()
    except OSError:
        return []
    if len(data) < SIZE:
        return []
    records = [data[HEADER + i * RECORD:HEADER + (i + 1) * RECORD] for i in range(SLOTS)]
    return [(record[:16][::-1].hex().upper(), record) for record in records if any(record[:16])]


def new_user(ident, name="Eden"):
    raw = bytes.fromhex(ident)[::-1]
    return raw + raw + int(time.time()).to_bytes(8, "little") + name.encode()[:32].ljust(32, b"\0") \
        + bytes(RECORD - 72)


def write_users(path, users):
    data = bytes(HEADER) + b"".join(record for _, record in users[:SLOTS])
    temporary = path.with_name("profiles.dat.switch2-tmp")
    temporary.write_bytes(data.ljust(SIZE, b"\0"))
    temporary.replace(path)


def newest(folder):
    """When the newest file in it was written; 0 without files."""
    latest = 0
    for root, _, files in os.walk(folder):
        for name in files:
            with contextlib.suppress(OSError):
                latest = max(latest, os.lstat(os.path.join(root, name)).st_mtime)
    return latest


def save_folders(saves):
    """{user ID: folder} of the users that have saves (the all-zero ID is the console's own)."""
    try:
        folders = [f for f in (saves / USERS).iterdir() if f.is_dir()]
    except OSError:
        return {}
    return {f.name.upper(): f for f in folders if len(f.name) == 32 and set(f.name.upper()) <= set("0123456789ABCDEF")
            and set(f.name) != {"0"} and newest(f)}


def move_saves(source, target):
    """Moves one user's saves to another. For a game both have, the newest goes to target and the other to source.
    Returns the number moved, and whether source still has saves."""
    moved = 0
    target.mkdir(parents=True, exist_ok=True)
    for title in sorted(source.iterdir()):
        there = target / title.name
        if not there.exists():
            title.rename(there)
            moved += 1
        elif newest(title) > newest(there):
            aside = target / f".{title.name}.switch2-swap"
            there.rename(aside)
            title.rename(there)
            aside.rename(title)
            moved += 1
        elif not newest(title):
            shutil.rmtree(title, ignore_errors=True)  # empty folders only
    with contextlib.suppress(OSError):
        source.rmdir()
    return moved, source.exists()


def emulator_running():
    return subprocess.run(["pgrep", "-f", rf"^{switch2.HOME}/[^ ]*\.AppImage"], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, check=False).returncode == 0


def avatar_dirs(builds, saves):
    """{folder name: its avators folder} of the emulators whose save folder is linked to the shared one."""
    found = {}
    for build in builds:
        if switch2.save_family(build) != "eden":
            continue
        folder = switch2.data_folder(build)
        own = switch2.emulator_save_dir(folder)
        if own.is_symlink() and own.resolve() == saves.resolve():
            found[folder] = own.parent.parent / AVATARS
    return found


def share_profiles(build=""):
    """Returns what was done, a line each; nothing when all is in place."""
    saves, shared = switch2.SAVES / "eden", switch2.SAVES / "eden-profile"
    # one that has yet to copy Eden's data is left alone until it has
    installed = [other for other in switch2.installed_builds() if not switch2.needs_import(other)]
    builds = ([build] if build else []) + installed
    for other in installed:
        if other != build and switch2.save_family(other) == "eden" \
                and (switch2.DATA_ROOT / switch2.data_folder(other)).is_dir():
            switch2.link_saves(other)
    todo = {}
    for folder, own in avatar_dirs(builds, saves).items():
        if own.is_symlink():
            continue  # ours, or a link the person made
        todo[folder] = own
    if not todo:
        return []
    if emulator_running():
        return ["profiles: an emulator is open; its user is shared with the others next time"]

    shared.mkdir(parents=True, exist_ok=True)
    lists = {folder: read_users(own / "profiles.dat") for folder, own in todo.items()}
    users = read_users(shared / "profiles.dat")
    folders, notes = save_folders(saves), []
    age = {ident: newest(folder) for ident, folder in folders.items()}
    if not users:
        main = max(age, key=age.get) if age else ""
        base = next((known for known in lists.values() if main in dict(known)), None) if main else \
            next((known for known in lists.values() if known), None)
        users = list(base) if base else [(main, new_user(main))] if main else []
        # first in the list = the one the emulators open
        users.sort(key=lambda user: user[0] != main)
    if users:
        main, known = users[0][0], {ident for ident, _ in users}
        several = {ident: record for found in lists.values() if len(found) > 1 for ident, record in found}
        same_person = [ident for ident in folders if ident not in known and ident not in several]
        if same_person:
            size = switch2.folder_size(saves)
            if size > shutil.disk_usage(switch2.USERDATA).free - (512 << 20):
                raise switch2.AddonError("not enough free space to copy the saves before bringing them together")
            backup = switch2.SAVES / f"eden-backup-{time.strftime('%Y%m%d-%H%M%S')}"
            result = subprocess.run(["cp", "-a", "--reflink=auto", str(saves), str(backup)], capture_output=True)
            if result.returncode != 0:
                shutil.rmtree(backup, ignore_errors=True)
                raise switch2.AddonError("the saves could not be copied first, so nothing was moved")
            notes.append(f"profiles: the saves as they were are in {backup}")
        records = {ident: record for found in lists.values() for ident, record in found}
        for ident in sorted(same_person, key=age.get, reverse=True):
            moved, left = move_saves(folders[ident], saves / USERS / main)
            if moved:
                notes.append(f"profiles: {moved} game save(s) of user {ident[:8]} are now with user {main[:8]}")
            if left:
                name = f"Older saves {len(users)}"
                record = bytearray(records.get(ident) or new_user(ident))
                record[40:72] = name.encode().ljust(32, b"\0")
                users.append((ident, bytes(record)))
                notes.append(f"profiles: older saves of the same games are kept with the user \"{name}\"")
        users += [(ident, record) for ident, record in several.items() if ident not in {u for u, _ in users}]
        if len(users) > SLOTS:
            notes.append(f"profiles: only the first {SLOTS} of {len(users)} users fit in the list")
        write_users(shared / "profiles.dat", users)

    for folder, own in todo.items():
        if own.is_dir():
            for picture in own.glob("*.jpg"):
                if not (shared / picture.name).exists():
                    shutil.copy2(picture, shared / picture.name)
            kept = own.with_name("avators.own")
            own.rename(kept if not kept.exists() else own.with_name(f"avators.own-{time.strftime('%Y%m%d-%H%M%S')}"))
        with contextlib.suppress(OSError):
            own.parent.parent.is_file() and own.parent.parent.unlink()  # as the emulators do
        own.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(shared, own)
        _open_first_user(folder)
    notes.append(f"profiles: {', '.join(todo)} use the shared user list in {shared}")
    return notes


def _open_first_user(folder):
    config = switch2.CONFIG_ROOT / folder / "qt-config.ini"
    if config.is_file():
        ini = switch2._qt_ini()(str(config))
        if ini.get("System", "current_user") is not None:
            ini.set("System", "current_user", "0", "false")
            ini.save()
