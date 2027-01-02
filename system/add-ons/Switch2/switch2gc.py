#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Makes Nintendo's GameCube controller for the Switch 2, and the Switch 2 Pro Controller, a wireless gamepad. Linux 7.4 has a
driver for them, but only for the cable.

They use Bluetooth in a way of their own: normal pairing makes them hang up, and nothing in Linux understands what they send. So
this talks to them through Linux's plain Bluetooth sockets, and passes it on as a virtual gamepad with the ID and buttons that Linux
7.4's own driver gives it. How it talks was learned from that driver (hid-nintendo.c, GPL-2.0-or-later), ndeadly's
switch2_controller_research, and switch2-controllers-linux (MIT, see helpers-licenses.txt), whose author uses it with real ones of both.

More than one app can come with this file, so it needs nothing else from Omakasera. They share a controller like this:
- Each app that paired one keeps its own list, <its name>.json in FOLDER, and runs `switch2gc.py <its name> <log file>` while it's there.
- Only the helper that holds IN_USE talks to controllers, and it serves everybody's. The others wait, and take over when it stops.
- A list says which controller each one is ("product"). Without that it's a GameCube one, as in the first version of this file.
- Whoever pairs one holds PAIRING. The helper that's running lets go when it sees that.
Keep the names of those files, what's in them, and WHO the same in every app.
"""
import contextlib
import ctypes
import errno
import fcntl
import json
import os
import select
import socket
import struct
import sys
import time
from pathlib import Path

USERDATA = Path(os.environ.get("OMK_USERDATA") or os.environ.get("USERDATA") or "/userdata")
FOLDER = USERDATA / "system/configs/switch2-gamecube"
IN_USE, PAIRING = "/var/run/switch2-gamecube.lock", "/var/run/switch2-gamecube-pairing.lock"
NINTENDO, GC2, PRO2 = 0x057E, 0x2073, 0x2069
X, Y, Z, RX, RY, RZ, HAT_X, HAT_Y = 0, 1, 2, 3, 4, 5, 16, 17   # Linux's names for the sticks, the triggers and the D-pad
PF_BLUETOOTH, L2CAP, HCI = 31, 0, 1
NOWHERE, CONTROL = 0xFFFF, 3                                   # no adapter in particular; the channel for managing them
FOUND, DONE, STATUS = 0x12, 1, 2
# where things are if it doesn't say; it's the same on every one of them so far
INPUT, COMMAND, ANSWER = "ab7de9be89fe49ad828f118f09df7fd2", "649d4ac98eb74e6caf441ea54fe5f005", "c765a961d9d84d36a20a5315b111836a"
HANDLES = {INPUT: (0x0A, 0x0B), COMMAND: (0x14, 0), ANSWER: (0x1A, 0x1B)}
KEY_1 = bytes.fromhex("00eabd4713893542c679ee07f2532c6c31")    # any will do, nothing is encrypted with them
KEY_2 = bytes.fromhex("0040b08a5fcd1f9b41125cacc63f38a073")
REST, FULL, SLACK = 30, 209, 35                                # triggers: at rest, all the way in, and how much they wobble
# (Linux's code, byte, bit), as in hid-nintendo.c. L and R are the clicks at the end of the triggers
BUTTONS = ((0x130, 4, 3), (0x131, 4, 2), (0x133, 4, 1), (0x134, 4, 0), (0x138, 6, 6), (0x139, 4, 6), (0x136, 6, 7), (0x137, 4, 7),
           (0x13A, 5, 0), (0x13B, 5, 1), (0x13C, 5, 4), (0xA7, 5, 5), (0x132, 5, 6))
# the Pro Controller's L, R, ZL and ZR are plain buttons, and it has stick clicks, and GL and GR on the back
PRO_BUTTONS = ((0x130, 4, 3), (0x131, 4, 2), (0x133, 4, 1), (0x134, 4, 0), (0x136, 6, 6), (0x137, 4, 6), (0x138, 6, 7), (0x139, 4, 7),
               (0x13A, 5, 0), (0x13B, 5, 1), (0x13D, 5, 3), (0x13E, 5, 2), (0x13C, 5, 4), (0xA7, 5, 5), (0x132, 5, 6),
               (0x224, 7, 1), (0x225, 7, 0))
TRY, PAUSE = 1, 2                                              # seconds. Looking for it all the time would hold up other controllers
IDLE, AFTER_IDLE = 900, 30
STANDBY, YIELD = 5, 30                                         # how often a waiting helper looks, and how long the other gets to let go
# the virtual gamepad, as Linux lists it
WHO = {"name": "Nintendo GameCube Controller", "bus": 5, "vendor": NINTENDO, "product": GC2, "version": 1,
       "keys": {b[0] for b in BUTTONS}, "axes": {X, Y, Z, RX, RY, RZ, HAT_X, HAT_Y}}
WHO_PRO = WHO | {"name": "Nintendo Switch 2 Pro Controller", "product": PRO2, "keys": {b[0] for b in PRO_BUTTONS}, "axes": WHO["axes"] - {Z, RZ}}
NAMES = {GC2: "GameCube controller for the Switch 2", PRO2: "Switch 2 Pro Controller"}
KNOWN = {GC2: (WHO, BUTTONS), PRO2: (WHO_PRO, PRO_BUTTONS)}


class Problem(Exception):
    """Something to tell the player, in plain words."""


def log(text):
    """Apps put their own here. The helper gets a file on its command line."""


# ---------------------------------------------------------------- sharing with other apps
def paired(app):
    """The app's own list. Its helper is on while this is there."""
    return FOLDER / f"{app}.json"


def saved():
    """[(address, kind)] of the ones that any app paired."""
    found = []
    for file in sorted(FOLDER.glob("*.json")):
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            for p in json.loads(file.read_text()):
                one = bytes.fromhex(p["address"].replace(":", ""))[::-1], int(p["kind"])
                if len(one[0]) == 6 and one not in found:
                    found.append(one)
    return found


def products(app=None):
    """Which controllers are paired, as product numbers: in this app, or in any."""
    found = set()
    for file in [paired(app)] if app else FOLDER.glob("*.json"):
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            found |= {int(p.get("product", GC2)) for p in json.loads(file.read_text()) if p["address"]}
    return found


def shared(app):
    """Whether another app has one paired too."""
    return any(f != paired(app) for f in FOLDER.glob("*.json"))


@contextlib.contextmanager
def held(path, seconds=0):
    """Gives whether we have the lock. Linux drops it when the program ends, however that happens."""
    until, got = time.monotonic() + seconds, False
    with open(path, "a") as f:
        while not got:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                got = True
            except BlockingIOError:
                if time.monotonic() >= until:
                    break
                time.sleep(.1)
        yield got


def pairing():
    """Whether an app is pairing one right now."""
    try:
        with open(PAIRING, "a") as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except BlockingIOError:
        return True


def wireless(product):
    """What Linux calls a driver for this one over Bluetooth."""
    return f"b0005g*v{NINTENDO:08X}p{product:08X}"


def has_driver(alias=wireless(GC2)):
    """Whether this Linux has a driver for a controller. For the GameCube one over Bluetooth, unless told otherwise."""
    folder = Path(os.environ.get("OMK_MODULES", f"/lib/modules/{os.uname().release}"))
    for name in ("modules.alias", "modules.builtin.modinfo"):
        with contextlib.suppress(OSError):
            if alias.encode() in (folder / name).read_bytes():
                return True
    return False


# ---------------------------------------------------------------- Bluetooth sockets
def libc(name, sock, address):
    """bind or connect. Python may be built without Bluetooth, but Linux takes the address either way."""
    lib = ctypes.CDLL(None, use_errno=True)
    if getattr(lib, name)(sock.fileno(), address, len(address)):
        code = ctypes.get_errno()
        if code != errno.EINPROGRESS:
            raise OSError(code, os.strerror(code))


def hci_socket(index, channel):
    sock = socket.socket(PF_BLUETOOTH, socket.SOCK_RAW | socket.SOCK_CLOEXEC, HCI)
    try:
        libc("bind", sock, struct.pack("<HHH", PF_BLUETOOTH, index, channel))
    except OSError:
        sock.close()
        raise
    return sock


def dial(mine, address, kind):
    """A socket that connects as soon as the controller is heard."""
    sock = socket.socket(PF_BLUETOOTH, socket.SOCK_SEQPACKET | socket.SOCK_NONBLOCK | socket.SOCK_CLOEXEC, L2CAP)
    try:
        sock.setsockopt(274, 4, b"\1\0")                       # low security: it hangs up when asked to pair the normal way
        libc("bind", sock, struct.pack("<HH6sHBx", PF_BLUETOOTH, 0, mine, 4, 1))
        libc("connect", sock, struct.pack("<HH6sHBx", PF_BLUETOOTH, 0, address, 4, kind))
    except OSError:
        sock.close()
        raise
    return sock


def first_to_answer(socks, seconds):
    """The first that got connected, or None."""
    until = time.monotonic() + seconds
    socks = list(socks)
    while socks and (left := until - time.monotonic()) > 0:
        for sock in select.select([], socks, [], left)[1]:
            if not sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
                return sock
            socks.remove(sock)
    return None


class Radio:
    """The part of Linux that manages Bluetooth adapters. BlueZ, which Batocera uses, keeps running beside it."""
    def __init__(self):
        self.sock = hci_socket(NOWHERE, CONTROL)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.sock.close()

    def ask(self, what, index=NOWHERE, data=b""):
        """(status, answer)"""
        self.sock.send(struct.pack("<HHH", what, index, len(data)) + data)
        until = time.monotonic() + 3
        while (left := until - time.monotonic()) > 0:
            event, where, body = self.hear(left)
            if event in (DONE, STATUS) and where == index and len(body) >= 3 and struct.unpack_from("<H", body)[0] == what:
                return body[2], body[3:]
        raise TimeoutError(f"Bluetooth: no answer to {what:#x}")

    def hear(self, seconds):
        if select.select([self.sock], [], [], seconds)[0]:
            data = self.sock.recv(4096)
            if len(data) >= 6:
                return *struct.unpack_from("<HH", data), data[6:]
        return 0, 0, b""

    def adapters(self):
        """[(number, address)] of those that are on and can do Low Energy. The one chosen in Batocera is first."""
        found, answer = [], self.ask(3)[1]
        for index in struct.unpack_from(f"<{struct.unpack_from('<H', answer)[0]}H", answer, 2):
            status, info = self.ask(4, index)
            if not status and len(info) >= 17 and struct.unpack_from("<I", info, 13)[0] & 0x201 == 0x201:
                found.append((index, info[:6]))
        chosen = ""
        with contextlib.suppress(OSError):
            for line in (USERDATA / "system/batocera.conf").read_text(errors="replace").splitlines():
                if line.startswith("bluetooth.adapter="):
                    chosen = line.partition("=")[2].strip().upper()
        return sorted(found, key=lambda a: (text(a[1]) != chosen, a[0]))


def adapter():
    """(number, address), or None"""
    try:
        with Radio() as radio:
            return next(iter(radio.adapters()), None)
    except (OSError, struct.error) as e:
        log(f"switch 2: {e!r}")
        return None


def text(address):
    return ":".join(f"{b:02X}" for b in reversed(address))


def advert(data):
    """(vendor, product, the address it belongs to) from what a Switch 2 controller calls out, or None."""
    while len(data) > 1 and data[0]:
        part, data = data[1:data[0] + 1], data[data[0] + 1:]
        if part[0] == 0xFF and part[1:3] == b"\x53\x05" and len(part) >= 19:
            return *struct.unpack_from("<HH", part, 6), part[13:19]
    return None


def look(radio, index, seconds, stop, wanted=(GC2,)):
    """(address, kind) of the first one of those that's being paired."""
    until, again, ours = time.monotonic() + seconds, 0, False
    try:
        while time.monotonic() < until and not stop.is_set():
            if time.monotonic() >= again:                      # Linux stops by itself after ten seconds
                again = time.monotonic() + 3
                ours |= not radio.ask(0x23, index, b"\6")[0]
            event, where, body = radio.hear(.5)
            if event == FOUND and where == index and len(body) >= 14:
                if advert(body[14:]) in [(NINTENDO, product, bytes(6)) for product in wanted]:
                    return body[:6], body[6]
    finally:
        if ours:
            with contextlib.suppress(OSError):
                radio.ask(0x24, index, b"\6")
    return None


# ---------------------------------------------------------------- talking to it
class Controller:
    def __init__(self, sock):
        self.sock, self.where, self.waiting, self.pad, self.last = sock, dict(HANDLES), [], None, {}
        self.sticks, self.rest = [None, None], (REST, REST)
        self.active, self.held = time.monotonic(), None
        self.product = GC2

    def receive(self, seconds):
        """The next message, or None. What it asks us is answered here."""
        if not select.select([self.sock], [], [], seconds)[0]:
            return None
        data = self.sock.recv(1024)
        if not data:
            raise ConnectionError("it hung up")
        if data[0] == 0x02:                                    # how long may a message be?
            self.sock.send(struct.pack("<BH", 0x03, 247))
        elif data[0] in (0x04, 0x06, 0x08, 0x0A, 0x0C, 0x0E, 0x10, 0x12, 0x16, 0x18, 0x20):
            self.sock.send(struct.pack("<BBHB", 0x01, data[0], 0, 0x06))
        elif data[0] == 0x1D:
            self.sock.send(b"\x1e")
        else:
            return data
        return b""

    def request(self, data):
        self.sock.send(data)
        until = time.monotonic() + 3
        while (left := until - time.monotonic()) > 0:
            got = self.receive(left)
            if got and got[0] == 0x1B:
                self.waiting.append(got)
            elif got and got[0] == 0x01 and len(got) >= 5 and got[1] == data[0]:
                raise LookupError(f"refused {data[:3].hex()}: {got[4]:#x}")
            elif got and got[0] == data[0] + 1:
                return got
        raise TimeoutError(f"no answer to {data[:3].hex()}")

    def explore(self):
        """Ask where everything is, in case a new firmware moves it."""
        found, start, last = {}, 1, None
        with contextlib.suppress(LookupError):                 # that's how it says there's no more
            while start < 0xFFFF:
                got = self.request(struct.pack("<BHH", 0x04, start, 0xFFFF))
                size = 4 if got[1] == 1 else 18
                for at in range(2, len(got) - size + 1, size):
                    handle, kind = struct.unpack_from("<H", got, at)[0], got[at + 2:at + size][::-1].hex()
                    if kind == "2902" and last:
                        found[last] = (found[last][0], handle)
                        last = None
                    elif len(kind) == 32:
                        found[kind], last = (handle, 0), kind
                    if handle < start:
                        return
                    start = handle + 1
        for kind, (handle, switch) in self.where.items():
            if kind in found and (found[kind][1] or not switch):
                self.where[kind] = found[kind]

    def listen(self, what):
        self.request(struct.pack("<BHH", 0x12, self.where[what][1], 1))

    def command(self, number, sub, data=b""):
        self.waiting.clear()
        self.sock.send(struct.pack("<BHBBBBBBH", 0x52, self.where[COMMAND][0], number, 0x91, 1, sub, 0, len(data), 0) + data)
        until, start = time.monotonic() + 2, struct.pack("<BH", 0x1B, self.where[ANSWER][0])
        while (left := until - time.monotonic()) > 0:
            got = self.receive(left)
            if got and got.startswith(start) and len(got) >= 11 and got[3] == number and got[6] == sub:
                if got[4] != 1:
                    raise LookupError(f"command {number:#x}/{sub:#x} was refused: {got[3:].hex()}")
                return got[11:]
        raise TimeoutError(f"no answer to command {number:#x}/{sub:#x}")

    def memory(self, at, size):
        got = self.command(2, 4, struct.pack("<BBHI", size, 0x7E, 0, at))
        if len(got) < 8 + size or got[0] != size or struct.unpack_from("<I", got, 4)[0] != at:
            raise LookupError(f"memory at {at:#x} came back wrong: {got.hex()}")
        return got[8:8 + size]

    def stick(self, factory, *own):
        """((middle, up, down) of X, the same of Y), or None when it was never measured."""
        for at in own:                                         # measured by the player, on the console
            with contextlib.suppress(LookupError):
                data = self.memory(at, 11)
                if data[:2] == b"\xb2\xa1":
                    return measured(data[2:])
        return measured(self.memory(factory, 9))

    def start(self):
        """Everything it wants to hear before it sends its buttons."""
        with contextlib.suppress(LookupError):
            self.request(struct.pack("<BH", 0x02, 247))
        self.explore()
        self.listen(ANSWER)
        about = self.memory(0x13000, 0x40)
        vendor, self.product = struct.unpack_from("<HH", about, 18)
        if vendor != NINTENDO or self.product not in KNOWN:
            raise Problem("That's another Switch 2 controller. Only the GameCube one and the Pro Controller work.")
        # research and Linux's driver disagree on where the C-stick's own measurements are, so both places are tried
        self.sticks = [self.stick(0x130A8, 0x1FC040), self.stick(0x130E8, 0x1FC060, 0x1FC080)]
        if self.product == GC2:
            self.rest = tuple(x if 0 < x < 128 else REST for x in self.memory(0x13140, 2))
        self.command(9, 7, b"\1\0\0\0")                        # the first light
        for sub in (2, 4):                                     # which parts to send: buttons, and sticks with triggers
            self.command(0x0C, sub, b"\3\0\0\0")

    def belong_to(self, mine):
        """From now on it calls this computer when a button is pressed."""
        self.command(0x15, 1, b"\0\2" + mine + mine)
        self.command(0x15, 4, KEY_1)
        self.command(0x15, 2, KEY_2)
        self.command(0x15, 3, b"\0")

    def hurry(self, index):
        """Ask for its buttons every 7.5 to 15 ms. Linux would settle for 30 to 50."""
        with contextlib.suppress(OSError):
            handle = struct.unpack_from("<H", self.sock.getsockopt(6, 2, 5))[0]
            with hci_socket(index, 0) as sock:
                sock.send(struct.pack("<BHBHHHHHHH", 1, 0x2013, 14, handle, 6, 12, 0, 400, 0, 0))

    # ------------------------------------------------------------ passing it on
    def wake(self):
        from evdev import AbsInfo, UInput
        who, buttons = KNOWN[self.product]
        stick, pull, cross = AbsInfo(0, -32768, 32767, 32, 128, 0), AbsInfo(0, 0, 4095, 32, 128, 0), AbsInfo(0, -1, 1, 0, 0, 0)
        self.pad = UInput({1: [b[0] for b in buttons], 3: [(a, stick) for a in (X, Y, RX, RY)] +
                           [(a, pull) for a in (Z, RZ) if a in who["axes"]] + [(a, cross) for a in (HAT_X, HAT_Y)]},
                          name=who["name"], vendor=who["vendor"], product=who["product"], version=who["version"], bustype=who["bus"])
        self.last = {}

    def handle(self, data):
        got = read(data, self.sticks, self.rest, self.product)
        if not got:
            return
        changed = False
        for kind, values in ((1, got[0]), (3, got[1])):
            for code, value in values.items():
                if self.last.get((kind, code)) != value:
                    self.last[kind, code] = value
                    self.pad.write(kind, code, value)
                    changed = True
        if changed:
            self.pad.syn()
        now = [*got[0].values(), *(round(v / 8192) for v in got[1].values())]
        if now != self.held:
            self.held, self.active = now, time.monotonic()

    def play(self, going):
        """Until it's gone. True when nobody touched it for a long time."""
        self.wake()
        self.listen(INPUT)
        self.active = time.monotonic()
        start = struct.pack("<BH", 0x1B, self.where[INPUT][0])
        look_again = 0
        while time.monotonic() < self.active + IDLE:
            if time.monotonic() >= look_again:
                look_again = time.monotonic() + 1
                if not going():
                    return False
            got = self.receive(1)
            if got and got.startswith(start):
                self.handle(got[3:])
        return True

    def close(self):
        if self.pad:
            self.pad.close()
            self.pad = None
        self.sock.close()


def pairs(data):
    """Two numbers of 12 bits in every 3 bytes."""
    return [n for a, b, c in zip(data[::3], data[1::3], data[2::3]) for n in (a | (b & 15) << 8, b >> 4 | c << 4)]


def measured(data):
    n = pairs(data[:9])
    return None if data[:9] == b"\xff" * 9 or 0 in n else ((n[0], n[2], n[4]), (n[1], n[3], n[5]))


def axis(value, m):
    middle, above, below = m or (2048, 2048, 2048)
    value -= middle
    return max(-32768, min(32767, int(value * 32768 / (above if value > 0 else below))))


def trigger(value, rest, click):
    if click:                                                  # all the way in, also when it measures a little less
        return 4095
    value = (value - rest) * 255 / (255 - rest)
    return max(0, min(4095, int((value - SLACK) * 4095 / (FULL - SLACK))))


def read(data, sticks=(None, None), rest=(REST, REST), product=GC2):
    """({button: down}, {axis: value}) from one report, or None when it's too short."""
    if len(data) < 0x3E:
        return None
    keys = {code: data[byte] >> bit & 1 for code, byte, bit in KNOWN[product][1]}
    (lx, ly), (rx, ry), cross = pairs(data[10:13]), pairs(data[13:16]), data[6]
    down, up, right, left = (cross >> bit & 1 for bit in range(4))
    left_m, right_m = (m or (None, None) for m in sticks)
    flip = lambda value: min(32767, -value)
    axes = {X: axis(lx, left_m[0]), Y: flip(axis(ly, left_m[1])), RX: axis(rx, right_m[0]), RY: flip(axis(ry, right_m[1])),
            HAT_X: right - left, HAT_Y: down - up}
    if product == GC2:
        axes |= {Z: trigger(data[0x3C], rest[0], keys[0x138]), RZ: trigger(data[0x3D], rest[1], keys[0x139])}
    return keys, axes


# ---------------------------------------------------------------- pairing, from the app
def pair(say, stop, seconds=60, wanted=(GC2,)):
    """Find one that's being paired, and make it this computer's. Returns (address, kind, product), for add().
    wanted: the ones this app sets the buttons up for. The Pro Controller only when it's asked for."""
    with held(PAIRING, 1) as ours:
        if not ours:
            raise Problem("Another app is pairing a controller right now. Finish that first.")
        with held(IN_USE, YIELD) as free:                      # a helper would answer it first
            if not free:
                raise Problem("Another app is using a Switch 2 controller and doesn't let go. Restart the computer and try again.")
            return find_and_pair(say, stop, seconds, wanted)


def add(app, address, kind, product=GC2):
    """The app's new list, as text, with this one in it."""
    try:
        known = [p for p in json.loads(paired(app).read_text()) if p["address"] != address]
    except (OSError, ValueError, KeyError, TypeError):         # there's none yet, or it's damaged
        known = []
    return json.dumps([*known, {"address": address, "kind": kind, "product": product}])


def find_and_pair(say, stop, seconds, wanted=(GC2,)):
    say("Hold the small Sync button until the lights move...")
    try:
        with Radio() as radio:
            mine = next(iter(radio.adapters()), None)
            if not mine:
                raise Problem("Bluetooth is off, or this computer has none that can do it. Turn it on in the main menu, under Controller Settings.")
            found = look(radio, mine[0], seconds, stop, wanted)
    except (OSError, struct.error) as e:
        log(f"switch 2: looking: {e!r}")
        raise Problem("Bluetooth didn't answer. Turn it off and on in the main menu, under Controller Settings, and try again.") from None
    if stop.is_set():
        raise Problem("Stopped. Nothing was changed.")
    if not found:
        raise Problem("No " + (" or ".join(NAMES[p] for p in wanted)) + " was found. Hold its Sync button until the lights move, and try again.")
    say("Found it. Pairing...")
    for left in (2, 1, 0):
        sock = c = None
        try:
            sock = dial(mine[1], *found)
            if not first_to_answer([sock], 8):
                raise TimeoutError("it didn't answer")
            c = Controller(sock)
            c.start()
            c.belong_to(mine[1])
            return text(found[0]), found[1], c.product
        except (OSError, LookupError, struct.error) as e:
            log(f"switch 2: pairing: {e!r}")
            if not left or stop.is_set():
                raise Problem("The controller was found, but pairing didn't work. Hold Sync and try again. If it keeps failing, please send a report from Help.") from None
            time.sleep(1)
        finally:
            if sock:
                sock.close()


# ---------------------------------------------------------------- the helper
def wait_for_one(mine, known):
    socks, got = [], None
    try:
        for address, kind in known:
            with contextlib.suppress(OSError):
                socks.append(dial(mine, address, kind))
        got = first_to_answer(socks, TRY)
    finally:
        for s in socks:
            if s is not got:
                s.close()
    return got


def nap(seconds, going):
    until = time.monotonic() + seconds
    while going() and (left := until - time.monotonic()) > 0:
        time.sleep(min(1, left))


def serve(going):
    """Connect controllers that call, one after the other."""
    mine, fails = None, 0
    while going():
        mine = mine or adapter()
        sock = mine and wait_for_one(mine[1], saved())
        if not sock:
            fails += 1
            if fails % 20 == 0:                                # another adapter, or it was turned off and on
                mine = None
            nap(PAUSE if mine else 5, going)
            continue
        c, idle, fails = Controller(sock), False, 0
        try:
            c.start()
            c.hurry(mine[0])
            log(f"switch 2: the {NAMES[c.product]} is a gamepad now")
            idle = c.play(going)
        except (OSError, LookupError, struct.error, Problem) as e:
            log(f"switch 2: {e!r}")
        finally:
            c.close()
        nap(AFTER_IDLE if idle else PAUSE, going)


def main(app):
    """Until the app's list is gone."""
    on = paired(app).exists
    while on():
        if pairing():
            time.sleep(1)
            continue
        with held(IN_USE) as ours:
            if ours:
                serve(lambda: on() and not pairing())
        if not ours:                                           # another app's helper does it
            nap(STANDBY, on)


if __name__ == "__main__":
    if len(sys.argv) > 2:
        def log(text):
            with contextlib.suppress(OSError), open(sys.argv[2], "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
    if len(sys.argv) < 2:
        sys.exit("Usage: switch2gc.py <app> [log file]")
    if not all(has_driver(wireless(product)) for product in KNOWN):
        try:
            main(sys.argv[1])
        except Exception as error:
            log(f"switch 2: {error!r}")
            sys.exit(1)
