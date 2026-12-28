"""Send a log to the developer: what is blanked, what is shown, and sending it to the real relay.

  python3 tests/test_send_log.py path/to/ps5bato/relay/worker.js

Needs Node 18 or newer for the relay part, which is left out when no worker.js is given."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ADDON = HERE.parent / "system/add-ons/Switch2"
TEMP = Path(tempfile.mkdtemp())
os.environ["USERDATA"] = str(TEMP)
os.environ.pop("DISPLAY", None)
sys.path.insert(0, str(ADDON))
import switch2  # noqa: E402
import switch2_profiles as profiles  # noqa: E402

switch2.HOME = TEMP / "addon"
switch2.HOME.mkdir()
done = 0


def check(condition, message=""):
    global done
    assert condition, message
    done += 1


def same(text, wanted):
    got = switch2.hide_private(text)
    check(got == wanted, f"{text!r}: wanted {wanted!r}, got {got!r}")


# ---- this computer: keys, a login and a named user
MASTER, TITLE_ID, TITLE_KEY = "a1b2c3d4e5f60718293a4b5c6d7e8f90", "0100f4c01a1e60000000000000000011", "0f1e2d3c4b5a69788796a5b4c3d2e1f0"
SHORT = "deadbeefcafe0123"
keys = TEMP / "system/.local/share/eglantine/keys"
keys.mkdir(parents=True)
(keys / "prod.keys").write_text(f"master_key_00 = {MASTER}\nshort_key = {SHORT}\nheader_key = {MASTER}{TITLE_KEY}\n")
(keys / "title.keys").write_text(f"{TITLE_ID} = {TITLE_KEY}\n")
avatars = TEMP / "system/.local/share/eglantine/nand" / profiles.AVATARS
avatars.mkdir(parents=True)
profiles.write_users(avatars / "profiles.dat", [("AB" * 16, profiles.new_user("AB" * 16, "Randy M")),
                                                ("CD" * 16, profiles.new_user("CD" * 16, "Eden"))])
switch2.scraper_settings = lambda: {"SS_USER": "bob", "SS_PASSWORD": "s3cr&t"}

# ---- blanking
same(f"loaded master_key_00 {MASTER} ok", "loaded master_key_00 [key] ok")
check(MASTER.upper() not in switch2.hide_private(f"dump {MASTER.upper()}{TITLE_KEY}"))
same(f"short {SHORT}", "short [key]")
same("some other key 0x" + "9f" * 16, "some other key 0x[key]")
same("not in my files: " + "7c" * 32, "not in my files: [key]")
check(TITLE_KEY not in switch2.hide_private((keys / "title.keys").read_text())
      and TITLE_ID not in switch2.hide_private((keys / "title.keys").read_text()))
same("/home/randy/Games/x.nsp and '/home/ann'", "/home/[user]/Games/x.nsp and '/home/[user]'")
same("user Randy M signed in", "user [user] signed in")
same("bob logged in with s3cr&t; bobsled", "[hidden] logged in with [hidden]; bobsled")
same("me@mail.example.com", "[email]")
same("10.0.0.197:36000 and 192.168.1.4.", "[address]:36000 and [address].")
same("mac 00:22:48:12:34:AB, 00-22-48-12-34-ab", "mac [address], [address]")
same("fe80::1c2d:3e4f:5a6b:7c8d%eth0", "[address]%eth0")
same("2001:db8:0:0:1:2:3:4", "[address]")
same("Authorization: Bearer xyz abc", "Authorization: [hidden]")
same("api_key = abc", "api_key = [hidden]")
same("github_pat_11AAAA", "[hidden]")
for kept in ("v1.2.3.4", "lichii-v1.2.3.4-linux", "version 2.0.5.0", "Version: 1.0.10.0", "firmware 23.0.0.1", "127.0.0.1", "0.0.0.5",
             "10:41:22 started", "Title ID 0100F4C01A1E6000", "commit " + "ab12" * 10, "Eden NX2", "::1",
             "ab" * 16 + ".nca", "cd" * 16 + ".cnmt.nca", "/userdata/roms/switch2/Mario Kart World.nsp",
             "Keys: prod.keys found in eglantine", "Common::Fs::Path", "GLIBC 2.41, Mesa 25.3.1"):
    same(kept, kept)

# ---- what is collected and sent
switch2.LOGS.mkdir(parents=True, exist_ok=True)
(switch2.LOGS / "switch2-launch.log").write_text(f"from 10.0.0.197\nkey {MASTER}\n/home/randy/x v1.2.3.4\n")
report = switch2.log_report(f"check: {TITLE_KEY}")
data = switch2.log_message(f" Broken for bob at 10.0.0.9 on v1.2.3.4 {MASTER} ", f"password: hunter2\nin /home/randy/x", report)
check(data["summary"] == "Broken for [hidden] at [address] on v1.2.3.4 [key]", data["summary"])
check(data["what"] == "password: [hidden]\nin /home/[user]/x", data["what"])
everything = json.dumps(data)
for private in (MASTER, TITLE_KEY, SHORT, "10.0.0.", "randy", "hunter2"):
    check(private not in everything, private)
check("v1.2.3.4" in data["logs"][0]["text"])
check(not {log["name"] for log in data["logs"]} & set(switch2.KEY_FILES))
long = switch2.log_message("x" * 70 + " " + MASTER, "", report)["summary"]
check(len(long) <= 80 and MASTER[:6] not in long)  # blanked before it is cut

# ---- the Manager's window, without yad
loader = importlib.machinery.SourceFileLoader("manager", str(ADDON / "switch2-manager"))
spec = importlib.util.spec_from_loader("manager", loader)
manager = importlib.util.module_from_spec(spec)
loader.exec_module(manager)
seen = []
kind = "Something is wrong"


def yad(*arguments, text=None):
    seen.append((" ".join(arguments), text or ""))
    return 0, f"{kind}\tWon't open 10.0.0.9\tIt broke\\nTwice\t" if "--form" in arguments else ""


manager.yad = yad
manager.show = lambda title, body: seen.append((title, body))
manager.ask = lambda title, body, yes: seen.append((title, body)) and False
manager.working = lambda heading, job: job(type("W", (), {"message": lambda *_: None, "percent": lambda *_: None})) \
    if heading.startswith("Sending") else "check text"


def use(port):
    switch2.log_relay = lambda: "https://relay.test/"
    real = urllib.request.Request

    def request(address, *rest, **options):
        return real(address.replace("https://relay.test", f"http://127.0.0.1:{port}"), *rest, **options)
    switch2.urllib.request.Request = request
    return lambda: json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/_issues"))


def relay(worker, *extra):
    process = subprocess.Popen(["node", str(HERE / "relay_server.mjs"), str(worker), *extra], stdout=subprocess.PIPE, text=True)
    running.append(process)
    original = getattr(relay, "original", urllib.request.Request)
    relay.original = original
    urllib.request.Request = original
    return use(int(process.stdout.readline()))


running = []
try:
    if len(sys.argv) > 1:
        issues = relay(sys.argv[1])
        check(switch2.log_ready() is True)
        # a problem, and both ways a test can go ("I tested this")
        for number, (kind, front) in enumerate({"Something is wrong": "", "I tested this: it works": "Test (works): ",
                                                "I tested this: it's not right": "Test (not right): "}.items()):
            seen.clear()
            manager.send_log()
            check([title for title, _ in seen if title == "Sent"] == ["Sent"], seen)
            sent = issues()
            check(len(sent) == number + 1, sent)
            check(sent[number]["address"].endswith("/repos/rmach89/Switch-2-for-Batocera/issues"), sent)
            title = f"[Log] {front}Won't open [address]"
            check(sent[number]["title"] == title and "> It broke\n> Twice" in sent[number]["body"], sent[number])
            check(kind in seen[0][0], "the choice is not in the window")
            preview = next(text for arguments, text in seen if "--text-info" in arguments)
            check(f"Title: {title}\n" in preview and "Sent from Switch 2 Manager" in sent[number]["body"])
        for _ in range(2):
            switch2.send_log(data)
        try:
            switch2.send_log(data)
            check(False, "the sixth log of the day was taken")
        except switch2.AddonError as error:
            check("Only 5 logs a day" in str(error))

        # nothing can be typed when the relay isn't ready: no key yet, or a relay from before /switch2/ready
        workers = [(sys.argv[1], "no-token")] + [(path,) for path in sys.argv[2:]]
        for worker in workers:
            issues = relay(*worker)
            seen.clear()
            manager.send_log()
            check([title for title, _ in seen] == ["Not available yet"] and issues() == [], (worker, seen))
    # no connection
    use(9)
    seen.clear()
    manager.send_log()
    check(seen[0][0] == "Not available yet" and "Can't reach the internet" in seen[0][1] and len(seen) == 1, seen)
finally:
    for process in running:
        process.kill()
print(f"all {done} checks passed" + ("" if len(sys.argv) > 1 else " (without the relay)"))
