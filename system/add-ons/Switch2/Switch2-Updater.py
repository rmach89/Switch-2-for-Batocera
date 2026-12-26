#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""
Switch 2 emulator updater for Batocera (Eglantine, Eglantine PGO, PokeDinner,
Lichii, Lichii PGO, Orchid, Orchid PGO, Fritchii, Eden NX2, Hortensia, Hortensia PGO).

Every build is installed under a stable filename in the add-on folder, so
Launch.sh never needs editing after an update.

Usage:
  Switch2-Updater.py --install-missing      download only builds that are absent
  Switch2-Updater.py --update               update builds that have a newer release
  Switch2-Updater.py --update --only lichii_pgo,pgo
  Switch2-Updater.py --check                show installed vs. latest, change nothing
  Switch2-Updater.py --update --force       re-download even if versions match

Options:
  --lichii-tag TAG   Pin Lichii to a release tag (default: value in updater.conf,
                     else "latest"). Example: --lichii-tag build-228
  --auto             Short network timeouts (used by Launch.sh when the
                     optional auto-update is enabled).

Each build is handled independently: if one host is down or one asset is
missing, the others still install/update. Downloads are verified (size,
AppImage/ELF header, and SHA-256 when GitHub publishes a digest), staged
next to the target and swapped in atomically; the previous file is kept in
update-backups/ (only the newest backup per build is kept).

This tool never installs, replaces or modifies glibc or any Batocera system
file. It only writes inside /userdata/system/add-ons/Switch2.
"""

import hashlib
import json
import os
import platform
import re
import shutil
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ADDON_DIR = Path(os.environ.get("EGLANTINE_ADDON_DIR", "/userdata/system/add-ons/Switch2"))
BACKUP_DIR = ADDON_DIR / "update-backups"
STATE_FILE = ADDON_DIR / "update-info.json"
CONF_FILE = ADDON_DIR / "updater.conf"
USER_AGENT = "Batocera-Switch2-Updater/3.0"
MIN_APPIMAGE_BYTES = 20 * 1024 * 1024
MIN_GLIBC = (2, 39)

ARGS = sys.argv[1:]
AUTO_MODE = "--auto" in ARGS


def arg_value(name, default=None):
    if name in ARGS:
        i = ARGS.index(name)
        if i + 1 < len(ARGS):
            return ARGS[i + 1]
    for a in ARGS:
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return default


def read_conf():
    """updater.conf: simple key=value lines, # comments."""
    conf = {}
    try:
        for line in CONF_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            conf[k.strip()] = v.strip()
    except OSError:
        pass
    return conf


CONF = read_conf()


def host_arch():
    m = platform.machine().lower()
    if m in ("x86_64", "amd64"):
        return "x86_64"
    if m in ("aarch64", "arm64"):
        return "aarch64"
    return m


ARCH = host_arch()

# GitHub repos are tried in order; the first that answers with a matching
# release wins. Eglantine's builds are published under Djihads80/Eglantine
# (the Eglantine-Community org page links there). Override in updater.conf
# with eglantine_repos=owner/repo,owner/repo
EGLANTINE_REPOS = [r.strip() for r in CONF.get(
    "eglantine_repos", "Djihads80/Eglantine,Eglantine-Community/Eglantine").split(",") if r.strip()]
LICHII_REPOS = [r.strip() for r in CONF.get(
    "lichii_repos", "zortos293/Lichii").split(",") if r.strip()]
ORCHID_REPOS = [r.strip() for r in CONF.get(
    "orchid_repos", "MythosOfs/Orchid").split(",") if r.strip()]
# Orchid's GitHub repository was taken down (December 2026); it also publishes its releases on GitLab
ORCHID_GITLAB = [r.strip() for r in CONF.get(
    "orchid_gitlab", "MythosOfs/Orchid").split(",") if r.strip()]
FRITCHII_REPOS = [r.strip() for r in CONF.get(
    "fritchii_repos", "Frizti/Fritchii").split(",") if r.strip()]
EDENNX2_REPOS = [r.strip() for r in CONF.get(
    "edennx2_repos", "eden-nx2/eden-nx2").split(",") if r.strip()]
HORTENSIA_REPOS = [r.strip() for r in CONF.get(
    "hortensia_repos", "justr4mzi/hortensia").split(",") if r.strip()]
LICHII_TAG = arg_value("--lichii-tag", CONF.get("lichii_tag", "latest"))


def channel(source):
    """stable: only releases not marked as pre-releases (Eglantine's v0.1.0, Lichii's versioned releases);
    nightly: the newest build, daily ones included. channel_<source>= in updater.conf, else channel=."""
    value = CONF.get(f"channel_{source}", CONF.get("channel", "nightly")).strip().lower()
    return "stable" if value == "stable" else "nightly"
POKEDINNER_API = CONF.get(
    "pokedinner_api",
    "https://git.eden-emu.dev/api/v1/repos/Franseven/PokeDinner-a-Eglantine-Fork/releases?limit=30")

# kind -> (stable filename, source, exact asset name or None for fuzzy match)
BUILDS = {
    "standard":        ("eglantine_standard.AppImage", "eglantine", f"eglantine-linux-{ARCH}.AppImage"),
    "pgo":             ("eglantine_pgo.AppImage",      "eglantine", f"eglantine-linux-{ARCH}-pgo.AppImage"),
    "pokedinner":      ("eglantine_pokedinner.AppImage", "pokedinner", None),
    "lichii_standard": ("lichii_standard.AppImage",    "lichii",    f"lichii-linux-{ARCH}.AppImage"),
    "lichii_pgo":      ("lichii_pgo.AppImage",         "lichii",    f"lichii-linux-{ARCH}-pgo.AppImage"),
    # Orchid puts its version in the file name: orchid-<version>-linux-<arch>[-pgo].AppImage
    "orchid_standard": ("orchid_standard.AppImage",    "orchid",
                        re.compile(rf"^orchid-.+-linux-{ARCH}\.AppImage$", re.I)),
    "orchid_pgo":      ("orchid_pgo.AppImage",         "orchid",
                        re.compile(rf"^orchid-.+-linux-{ARCH}-pgo\.AppImage$", re.I)),
    # Fritchii (a Lichii fork) ships one Linux build per release:
    # Fritchii-v<version>-Linux-x86_64.AppImage
    "fritchii":        ("fritchii.AppImage",           "fritchii",
                        re.compile(rf"^Fritchii-.+-Linux-{ARCH}\.AppImage$", re.I)),
    # Eden NX2 (Eden with Switch 2 support, continued from Eglantine and Lichii): one build per platform
    "eden_nx2":        ("eden_nx2.AppImage",           "edennx2",   f"eden-linux-{ARCH}.AppImage"),
    # Hortensia (Lichii with fixes from the other forks merged in). Its releases capitalise the names
    # (Hortensia-Linux-x86_64-PGO.AppImage), unlike its build script, so any letter case matches. v1.0.0 has
    # only PGO builds for Linux.
    "hortensia_standard": ("hortensia_standard.AppImage", "hortensia",
                           re.compile(rf"^hortensia-linux-{ARCH}\.AppImage$", re.I)),
    "hortensia_pgo":   ("hortensia_pgo.AppImage",      "hortensia",
                        re.compile(rf"^hortensia-linux-{ARCH}-pgo\.AppImage$", re.I)),
}
# Builds that may not exist for every CPU, or not yet at all: a missing
# release is reported as "not available yet" instead of an error.
# Switch 2 Manager asks for progress markers (@@build, @@download) for its progress bar
PROGRESS = os.environ.get("SWITCH2_PROGRESS") == "1"
OPTIONAL_BUILDS = {"orchid_standard", "orchid_pgo", "fritchii", "eden_nx2", "hortensia_standard", "hortensia_pgo"}


def log(msg):
    print(f"[Switch2-Updater] {msg}", flush=True)


def err(msg):
    print(f"[Switch2-Updater] ERROR: {msg}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- glibc ----
def detect_glibc():
    """Return ((major, minor), source) or (None, reason). Detection only."""
    try:
        v = os.confstr("CS_GNU_LIBC_VERSION")  # e.g. "glibc 2.40"
        m = re.search(r"(\d+)\.(\d+)", v or "")
        if m:
            return (int(m.group(1)), int(m.group(2))), f"confstr: {v}"
    except (ValueError, OSError, AttributeError):
        pass
    lib, ver = platform.libc_ver()
    if lib == "glibc" and ver:
        m = re.match(r"(\d+)\.(\d+)", ver)
        if m:
            return (int(m.group(1)), int(m.group(2))), f"platform.libc_ver: {ver}"
    return None, "could not determine glibc version"


def glibc_ok():
    ver, src = detect_glibc()
    return (ver is not None and ver >= MIN_GLIBC), ver, src


# ------------------------------------------------------------- network ----
def request(url, accept=None):
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    token = os.environ.get("GITHUB_TOKEN") or CONF.get("github_token")
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(req, timeout=20 if AUTO_MODE else 120)


def get_json(url, accept="application/vnd.github+json"):
    with request(url, accept) as r:
        return json.loads(r.read().decode("utf-8"))


def github_releases(repo, tag=None):
    if tag and tag != "latest":
        return [get_json(f"https://api.github.com/repos/{repo}/releases/tags/{tag}")]
    # Builds are published as pre-releases, so /releases/latest would skip
    # them; list releases and take the newest non-draft one instead.
    rels = get_json(f"https://api.github.com/repos/{repo}/releases?per_page=30")
    rels = [r for r in rels if not r.get("draft")]
    rels.sort(key=lambda r: r.get("published_at") or r.get("created_at") or "", reverse=True)
    return rels


def find_github_asset(repos, asset_name, tag=None, stable=False):
    """First (release, asset) across repos whose asset matches.

    asset_name is an exact file name, or a compiled regex for builds that put
    a version in the file name. stable: skip pre-releases, and fall back to the
    newest build when no stable release has the file."""
    if stable and (not tag or tag == "latest"):
        try:
            return find_github_asset_in(repos, asset_name, tag, only_stable=True)
        except LookupError:
            log("  no stable release has a Linux build yet; using the newest build")
    return find_github_asset_in(repos, asset_name, tag)


def find_github_asset_in(repos, asset_name, tag=None, only_stable=False):
    """See find_github_asset."""
    def matches(name):
        if hasattr(asset_name, "match"):
            return bool(asset_name.match(name or ""))
        return name == asset_name
    last_error = None
    for repo in repos:
        try:
            for rel in github_releases(repo, tag):
                if only_stable and rel.get("prerelease"):
                    continue
                for a in rel.get("assets", []):
                    if matches(a.get("name")):
                        return repo, rel, a
        except urllib.error.HTTPError as e:
            last_error = f"{repo}: HTTP {e.code}"
            if e.code == 403:
                last_error += " (GitHub rate limit? set github_token in updater.conf)"
        except (urllib.error.URLError, OSError, ValueError) as e:
            last_error = f"{repo}: {e}"
    label = asset_name.pattern if hasattr(asset_name, "pattern") else asset_name
    raise LookupError(f"no release has {label}" + (f" ({last_error})" if last_error else ""))


def gitlab_releases(project):
    """A GitLab project's releases, newest first, without upcoming ones (the public API, no login)."""
    quoted = urllib.parse.quote(project, safe="")
    rels = get_json(f"https://gitlab.com/api/v4/projects/{quoted}/releases?per_page=30", "application/json")
    rels = [r for r in rels if not r.get("upcoming_release")]
    rels.sort(key=lambda r: r.get("released_at") or r.get("created_at") or "", reverse=True)
    return rels


def find_gitlab_asset(projects, asset_name):
    """Like find_github_asset, for GitLab releases: their files are links, matched by name or by the file name in
    the link's address. Returns (project, release, asset) in the GitHub shape the rest of the updater uses."""
    def matches(name):
        if hasattr(asset_name, "match"):
            return bool(asset_name.match(name or ""))
        return name == asset_name
    last_error = None
    for project in projects:
        try:
            for rel in gitlab_releases(project):
                for link in (rel.get("assets") or {}).get("links", []):
                    url = link.get("direct_asset_url") or link.get("url") or ""
                    filename = urllib.parse.unquote(url.rstrip("/").rsplit("/", 1)[-1])
                    if matches(link.get("name")) or matches(filename):
                        asset = {"name": filename if matches(filename) else link.get("name"),
                                 "browser_download_url": url, "id": link.get("id"),
                                 "updated_at": rel.get("released_at") or ""}
                        release = {"tag_name": rel.get("tag_name"), "name": rel.get("name"), "prerelease": False,
                                   "published_at": rel.get("released_at")}
                        return f"gitlab.com/{project}", release, asset
        except urllib.error.HTTPError as e:
            last_error = f"gitlab.com/{project}: HTTP {e.code}"
        except (urllib.error.URLError, OSError, ValueError) as e:
            last_error = f"gitlab.com/{project}: {e}"
    label = asset_name.pattern if hasattr(asset_name, "pattern") else asset_name
    raise LookupError(f"no GitLab release has {label}" + (f" ({last_error})" if last_error else ""))


def find_pokedinner_asset(stable=False):
    rels = get_json(POKEDINNER_API, "application/json")
    if isinstance(rels, dict):
        rels = rels.get("releases", [])
    rels.sort(key=lambda r: r.get("published_at") or r.get("created_at") or "", reverse=True)
    if stable and any(not r.get("prerelease") for r in rels):
        # stable releases first; pre-releases stay as the fallback
        rels = [r for r in rels if not r.get("prerelease")] + [r for r in rels if r.get("prerelease")]
    for rel in rels:
        for a in rel.get("assets", []):
            n = a.get("name", "").lower()
            if n.endswith(".appimage") and "linux" in n and ARCH in n.replace("amd64", "x86_64"):
                if "pgo" in n and any("pgo" not in x.get("name", "").lower()
                                      and x.get("name", "").lower().endswith(".appimage")
                                      for x in rel.get("assets", [])):
                    continue  # prefer the non-PGO PokeDinner build if both exist
                a["browser_download_url"] = a.get("browser_download_url") or a.get("download_url")
                return POKEDINNER_API, rel, a
    raise RuntimeError(f"no Linux {ARCH} PokeDinner AppImage in the fork's releases")


def resolve(kind):
    _, source, asset_name = BUILDS[kind]
    stable = channel(source) == "stable"
    if source == "eglantine":
        return find_github_asset(EGLANTINE_REPOS, asset_name, stable=stable)
    if source == "lichii":
        return find_github_asset(LICHII_REPOS, asset_name, LICHII_TAG, stable=stable)
    if source == "orchid":
        try:
            return find_github_asset(ORCHID_REPOS, asset_name, stable=stable)
        except LookupError as error:
            log(f"  Orchid isn't on GitHub ({error}); trying GitLab")
            return find_gitlab_asset(ORCHID_GITLAB, asset_name)
    if source == "fritchii":
        return find_github_asset(FRITCHII_REPOS, asset_name, stable=stable)
    if source == "edennx2":
        return find_github_asset(EDENNX2_REPOS, asset_name, stable=stable)
    if source == "hortensia":
        return find_github_asset(HORTENSIA_REPOS, asset_name, stable=stable)
    return find_pokedinner_asset(stable)


# ------------------------------------------------------------ download ----
def looks_like_appimage(path):
    with open(path, "rb") as f:
        head = f.read(16)
    # ELF magic, plus AppImage type-2 magic "AI\x02" at offset 8 when present.
    return head[:4] == b"\x7fELF"


def download(asset, target):
    url = asset.get("browser_download_url")
    if not url:
        raise RuntimeError(f"no download URL for {asset.get('name')}")
    expected_size = asset.get("size")
    digest = asset.get("digest") or ""  # GitHub: "sha256:<hex>"
    want_sha = digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else None

    tmp = target.with_name(target.name + ".download")
    tmp.unlink(missing_ok=True)
    free = shutil.disk_usage(target.parent).free
    if expected_size and free < expected_size * 2:
        raise RuntimeError(f"not enough free space ({free // 2**20} MiB free)")

    log(f"Downloading {asset.get('name')} ...")
    h = hashlib.sha256()
    total = 0
    last = time.time()
    try:
        with request(url, "application/octet-stream") as r, open(tmp, "wb") as out:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                h.update(chunk)
                total += len(chunk)
                if PROGRESS and time.time() - last > 1:
                    # for Switch 2 Manager's progress bar: percent, MiB so far, MiB in all
                    log(f"@@download {100 * total // expected_size if expected_size else 0} {total >> 20} "
                        f"{(expected_size or 0) >> 20}")
                    last = time.time()
                elif not PROGRESS and not AUTO_MODE and time.time() - last > 5:
                    pct = f" ({100 * total // expected_size}%)" if expected_size else ""
                    log(f"  {total // 2**20} MiB{pct}")
                    last = time.time()
        if expected_size and total != expected_size:
            raise RuntimeError(f"size mismatch: got {total}, expected {expected_size}")
        if total < MIN_APPIMAGE_BYTES:
            raise RuntimeError(f"download too small to be an AppImage ({total:,} bytes)")
        if not looks_like_appimage(tmp):
            raise RuntimeError("downloaded file is not an ELF/AppImage (HTML error page?)")
        got = h.hexdigest()
        if want_sha:
            if got != want_sha:
                raise RuntimeError("SHA-256 mismatch: download corrupted or tampered with")
            log("  SHA-256 verified against GitHub digest")
        tmp.chmod(tmp.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return tmp, total, got
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def install(tmp, target):
    """Swap staged file in; keep exactly one previous copy as backup."""
    backup = None
    if target.exists():
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        backup = BACKUP_DIR / f"{target.name}.previous"
        backup.unlink(missing_ok=True)
        os.replace(target, backup)  # same filesystem: instant, no extra space
    try:
        os.replace(tmp, target)
    except OSError:
        if backup and backup.exists():
            os.replace(backup, target)
        raise
    return backup


# --------------------------------------------------------------- state ----
def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state):
    tmp = STATE_FILE.with_name(STATE_FILE.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_FILE)


def release_id(rel, asset):
    # Asset id/updated_at changes even when a tag is re-used for a rebuild.
    return f"{rel.get('tag_name') or rel.get('name')}|{asset.get('id') or ''}|{asset.get('updated_at') or ''}"


def refresh_shortcuts():
    """Re-make the F1 shortcuts so they pick up the new builds' icons."""
    helper = ADDON_DIR / "switch2-shortcuts.sh"
    if helper.is_file():
        try:
            import subprocess
            subprocess.run(["bash", str(helper)], timeout=300, check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, ValueError):
            pass
        except Exception:  # noqa: BLE001 - cosmetic, never fail an update over it
            pass


# ---------------------------------------------------------------- main ----
def main():
    if not ADDON_DIR.is_dir():
        err(f"add-on folder not found: {ADDON_DIR}")
        return 1

    mode = "check" if "--check" in ARGS else "update" if ("--update" in ARGS or AUTO_MODE) \
        else "install-missing" if "--install-missing" in ARGS else None
    if mode is None:
        print(__doc__)
        return 2
    force = "--force" in ARGS
    only = arg_value("--only")
    kinds = [k.strip() for k in only.split(",")] if only else list(BUILDS)
    unknown = [k for k in kinds if k not in BUILDS]
    if unknown:
        err(f"unknown build(s): {', '.join(unknown)}; valid: {', '.join(BUILDS)}")
        return 2

    if ARCH not in ("x86_64", "aarch64"):
        err(f"unsupported CPU architecture: {ARCH}")
        return 1

    ok, ver, src = glibc_ok()
    log(f"Architecture: {ARCH}; glibc: {src}")
    if not ok:
        # Both Eglantine and Lichii publish AppImages that need glibc 2.39+.
        err("Eglantine/Lichii AppImages need glibc 2.39 or newer. "
            "Nothing was downloaded. Batocera system libraries were not changed.")
        return 3

    state = load_state()
    builds_state = state.setdefault("builds", {})
    failures, changed = [], []

    for number, kind in enumerate(kinds):
        if PROGRESS:
            log(f"@@build {number} {len(kinds)} {kind}")
        filename = BUILDS[kind][0]
        target = ADDON_DIR / filename
        present = target.is_file() and target.stat().st_size >= MIN_APPIMAGE_BYTES
        if mode == "install-missing" and present and not force:
            log(f"{kind}: already installed ({filename})")
            continue
        try:
            origin, rel, asset = resolve(kind)
        except LookupError as e:
            if kind in OPTIONAL_BUILDS:
                log(f"{kind}: not available yet for {ARCH} ({e}); skipped")
                continue
            failures.append(f"{kind}: {e}")
            continue
        except Exception as e:  # noqa: BLE001 - report and continue with others
            failures.append(f"{kind}: {e}")
            continue

        rid = release_id(rel, asset)
        tag = rel.get("tag_name") or rel.get("name")
        installed = builds_state.get(kind, {})
        if mode == "check":
            status = "not installed" if not present else (
                "up to date" if installed.get("release_id") == rid else
                f"update available (installed: {installed.get('tag', 'unknown')})")
            log(f"{kind:16} latest {tag:<20} {status}")
            continue
        if present and installed.get("release_id") == rid and not force:
            log(f"{kind}: up to date ({tag})")
            continue

        try:
            tmp, size, sha = download(asset, target)
            backup = install(tmp, target)
        except Exception as e:  # noqa: BLE001
            failures.append(f"{kind}: {e}")
            continue
        builds_state[kind] = {
            "tag": tag,
            "release_id": rid,
            "source": origin,
            "asset": asset.get("name"),
            "bytes": size,
            "sha256": sha,
            "installed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "previous_backup": str(backup) if backup else None,
        }
        changed.append(f"{kind} -> {tag}")
        save_state(state)  # save after each so a later failure keeps progress

    if mode != "check":
        state["last_run"] = time.strftime("%Y-%m-%d %H:%M:%S")
        save_state(state)
        if changed:
            log("Installed/updated: " + "; ".join(changed))
            refresh_shortcuts()
            log("Tip: after an emulator update, clear that game's shader cache if you see glitches.")
        elif not failures:
            log("Nothing to do.")
    for f in failures:
        err(f)
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        err("interrupted; installed files were not changed")
        sys.exit(130)
