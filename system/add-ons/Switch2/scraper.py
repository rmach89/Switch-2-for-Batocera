# Switch 2 artwork and details: the add-on's own artwork, then ScreenScraper, LaunchBox, IGDB, TheGamesDB and others.
# SPDX-License-Identifier: GPL-2.0-or-later
# Ported from PS5 on Batocera (github.com/rmach89/ps5bato).
"""Each site is asked for Nintendo Switch 2 games only. What the first site does not have is filled in from the next.
Each site's number for the Switch 2 is looked up by name the first time it is asked, because the sites added the
console at different times and some may not have it yet."""

from __future__ import annotations

import contextlib
import difflib
import html
import json
import os
import re
import shutil
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

AGENT = "switch2bato (Switch 2 for Batocera add-on)"
SITES = {"switch2bato": "Switch 2 for Batocera", "screenscraper": "ScreenScraper", "launchbox": "LaunchBox",
         "igdb": "IGDB", "thegamesdb": "TheGamesDB", "steamgriddb": "SteamGridDB", "rawg": "RAWG",
         "giantbomb": "Giant Bomb", "mobygames": "MobyGames"}
# how the sites name the Switch 2; each site's own number for it is found from these
SWITCH2_NAMES = ("nintendo switch 2", "switch 2", "switch2", "nsw2", "ns2")
SECRETS = {"SS_DEVID", "SS_DEVPASSWORD", "SS_PASSWORD", "IGDB_SECRET", "TGDB_KEY", "SGDB_KEY", "RAWG_KEY", "GB_KEY",
           "MOBY_KEY"}


def is_switch2(*names):
    """Whether any of a site's names for a console is the Switch 2 (and not the first Switch)."""
    return any(" ".join(str(name or "").lower().replace("™", "").split()) in SWITCH2_NAMES for name in names)


def same_title_id(a, b):
    """Switch title IDs: a game's update and add-ons share its first 13 digits, so those are compared."""
    a, b = (a or "").strip().upper(), (b or "").strip().upper()
    return len(a) == len(b) == 16 and a[:13] == b[:13]
DETAILS = ("desc", "rating", "releasedate", "developer", "publisher", "genre", "genres", "players")
# EmulationStation's own genre numbers (its genres.xml, the same as ScreenScraper's), for its genre filter.
# Words in the sites' genre names, most specific first; a sub-genre comes after its parent, as EmulationStation
# writes them.
GENRE_WORDS = (("action rpg", "8,20688"), ("action role", "8,20688"), ("japanese rpg", "8,20696"),
               ("jrpg", "8,20696"), ("tactical rpg", "8,20694"), ("mmo", "8,20690"), ("role", "8"), ("rpg", "8"),
               ("first-person shooter", "2646,3024"), ("first person shooter", "2646,3024"), ("fps", "2646,3024"),
               ("third-person shooter", "2646,2899"), ("third person shooter", "2646,2899"),
               ("shoot'em up", "79"), ("shmup", "79"), ("shooter", "2646"), ("shoot", "2646"),
               ("survival horror", "20680"), ("horror", "20680"), ("point-and-click", "13,3237"),
               ("point and click", "13,3237"), ("visual novel", "13,20674"), ("interactive movie", "13,20676"),
               ("adventure", "13"), ("platform", "7"), ("beat", "1"), ("hack and slash", "10"),
               ("fight", "14"), ("racing", "28"), ("driving", "28"), ("strategy", "27"), ("puzzle", "26"),
               ("simulat", "40"), ("music", "425"), ("rhythm", "425,2925"), ("party", "34"),
               ("compilation", "34"), ("soccer", "685,2847"), ("football", "685,2846"),
               ("basketball", "685,2852"), ("golf", "685,2913"), ("tennis", "685,2867"), ("sport", "685"),
               ("pinball", "31"), ("board", "33"), ("card", "2872"), ("educational", "30"), ("casual", "171"),
               ("action", "10"))


def genre_ids(text):
    """EmulationStation's genre numbers for a site's genre names, such as "Action, Adventure"."""
    ids = []
    for part in re.split(r"[,/;|]", (text or "").lower()):
        part = part.strip()
        for word, numbers in GENRE_WORDS:
            if word in part:
                ids += [n for n in numbers.split(",") if n not in ids]
                break
    return ",".join(ids)
PICTURES = ("screenshot", "box", "boxback", "box3d", "logo", "fanart", "titleshot", "disc")
# "disc" is the game card; EmulationStation keeps it in its cartridge field
# What EmulationStation can show, and the kinds of artwork each can take:
# (gamelist field, name in the windows, kinds, file name ending)
SLOTS = (("image", "Picture", ("screenshot", "box"), "image"), ("thumbnail", "Box front", ("box",), "thumb"),
         ("boxback", "Box back", ("boxback",), "boxback"), ("boxart", "3D box", ("box3d",), "box3d"),
         ("marquee", "Logo", ("logo",), "marquee"), ("fanart", "Fan art", ("fanart",), "fanart"),
         ("titleshot", "Title screen", ("titleshot",), "titleshot"), ("cartridge", "Game card", ("disc",), "disc"),
         ("video", "Video", ("video",), "video"), ("manual", "Manual", ("manual",), "manual"))
# not pictures: no preview, and their own folder in the ROM folder
FILES = {"video": "videos", "manual": "manuals"}


def media_folder(field):
    return FILES.get(field, "images")
PER_KIND = 4  # pictures of one kind offered from one site


def slots(box="front"):
    """SLOTS, with the box in the game list taken from 3D boxes first when BOX=3d."""
    if box != "3d":
        return SLOTS
    return tuple((field, name, ("box3d", "box"), ending) if field == "thumbnail" else (field, name, kinds, ending)
                 for field, name, kinds, ending in SLOTS)
MAX_PICTURE = 40 * 1024 * 1024
MAX_VIDEO = 200 * 1024 * 1024


class SiteError(Exception):
    """A site that cannot be used now. The text is safe to show: it never holds a login."""


# ------------------------------------------------------------------- settings

class Settings:
    def __init__(self, path, es_settings=None):
        self.path, self.values = Path(path), {}
        if es_settings and Path(es_settings).is_file():
            # logins already saved in EmulationStation's own scraper settings
            names = {"ScreenScraperUser": "SS_USER", "ScreenScraperPass": "SS_PASSWORD",
                     "IGDBClientID": "IGDB_ID", "IGDBSecret": "IGDB_SECRET"}
            try:
                for item in ET.parse(es_settings).getroot().iter("string"):
                    if item.get("name") in names and item.get("value"):
                        self.values[names[item.get("name")]] = item.get("value")
            except ET.ParseError:
                pass
        self.saved = {}
        if self.path.is_file():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                key, separator, value = line.partition("=")
                if separator and not line.startswith("#"):
                    self.saved[key.strip()] = value.strip()
        self.values.update({key: value for key, value in self.saved.items() if value})

    def get(self, key, default=""):
        return self.values.get(key, default)

    def save(self, changes):
        self.saved.update({key: value.strip().replace("\n", "") for key, value in changes.items()})
        self.values.update(self.saved)
        temporary = self.path.with_suffix(".new")
        with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as file:
            file.writelines(f"{key}={value}\n" for key, value in sorted(self.saved.items()))
        os.replace(temporary, self.path)

    def chosen(self):
        """The sites ticked; a site added after the choice was saved counts as ticked."""
        known = self.get("SITES_ALL", ",".join(SITES)).split(",")
        ticked = self.get("SITES", ",".join(SITES)).split(",")
        return [name for name in SITES if name in ticked or name not in known]

    def order(self):
        return [name for name in self.chosen() if self.ready(name)]

    def ready(self, site):
        if site == "screenscraper" and RELAY and not (self.get("SS_DEVID") and self.get("SS_DEVPASSWORD")):
            return True  # the relay's developer login
        if site in RELAY_SITES and RELAY:
            return True  # the person's own key, or the relay's
        needed = {"switch2bato": (), "screenscraper": ("SS_DEVID", "SS_DEVPASSWORD"), "igdb": ("IGDB_ID", "IGDB_SECRET"),
                  "thegamesdb": ("TGDB_KEY",), "launchbox": (), "steamgriddb": ("SGDB_KEY",),
                  "rawg": ("RAWG_KEY",), "giantbomb": ("GB_KEY",), "mobygames": ("MOBY_KEY",)}[site]
        return all(self.get(key) for key in needed)


# ------------------------------------------------------------------- matching

def plain(title):
    text = unicodedata.normalize("NFKD", html.unescape(title or "")).lower()
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[™®©]|\(tm\)|\(r\)", "", text).replace("&", " and ")
    text = re.sub(r"[’'`]", "", text)
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def words_to_search(title):
    """The title as a person would type it: without trade marks, brackets or edition names."""
    text = re.sub(r"[™®©]|\[[^\]]*\]|\([^)]*\)", " ", title)
    return " ".join(text.split())


def likeness(wanted, found):
    a, b = plain(wanted), plain(found)
    if not a or not b:
        return 0.0
    if a == b or a.replace(" ", "") == b.replace(" ", ""):
        return 1.0
    number = r"\b(?:\d+|[ivx]{1,4})\b"
    # "Nintendo Switch 2 Edition" and the like are the same game; the 2 is not a sequel number
    a, b = (re.sub(r"\b(?:nintendo )?switch 2\b", " ", text) for text in (a, b))
    if re.findall(number, a) != re.findall(number, b):
        return 0.0
    extra = r"\b(?:nintendo|switch|ns2|standard|deluxe|digital|edition|version|the|a)\b"
    short = re.sub(extra, " ", a).split()
    other = re.sub(extra, " ", b).split()
    if short and short == other:
        return 0.97
    return difflib.SequenceMatcher(None, a, b).ratio()


def best(title, games):
    """games: [(names, result)]. Returns the result whose name matches, or None rather than a guess."""
    rated = [(max((likeness(title, name) for name in names), default=0), index)
              for index, (names, _) in enumerate(games)]
    score, index = max(rated, key=lambda item: (item[0], -item[1]), default=(0, 0))
    return games[index][1] if score >= 0.9 else None


# ------------------------------------------------------------------- network

def fetch(url, data=None, headers=None, limit=20 * 1024 * 1024, timeout=30):
    if not url.startswith("https://"):
        raise SiteError("refused an address that is not secure")
    request = urllib.request.Request(url, data=data, headers={"User-Agent": AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(limit + 1)
    except urllib.error.HTTPError as error:
        raise SiteError({401: "the login was refused", 403: "the login was refused", 404: "not found",
                         423: "the site is closed for maintenance", 429: "too many requests, try again later",
                         430: "today's limit is used up", 431: "today's limit is used up"}
                        .get(error.code, f"the site answered with error {error.code}")) from None
    except (OSError, ValueError):
        raise SiteError("the site could not be reached") from None
    if len(body) > limit:
        raise SiteError("the answer was too large")
    return body


def fetch_json(url, **options):
    try:
        return json.loads(fetch(url, **options))
    except ValueError:
        raise SiteError("the site gave an answer that could not be read") from None


def query(**values):
    return urllib.parse.urlencode({key: value for key, value in values.items() if value not in ("", None)})


def date(text):
    """EmulationStation's form of a date: 20201112T000000."""
    match = re.match(r"(\d{4})(?:-(\d\d))?(?:-(\d\d))?", text or "")
    return f"{match[1]}{match[2] or '01'}{match[3] or '01'}T000000" if match else ""


def share(value, highest):
    try:
        return f"{min(max(float(value) / highest, 0), 1):.2f}"
    except (TypeError, ValueError):
        return ""


# --------------------------------------------------------------------- sites

class ScreenScraper:
    def __init__(self, settings, report, folder):
        self.settings, self.number = settings, None

    def own_login(self):
        return bool(self.settings.get("SS_DEVID") and self.settings.get("SS_DEVPASSWORD"))

    def login(self):
        """The query's login: the person's own developer login, or none (the relay adds the add-on's). A
        ScreenScraper account of their own is passed either way, for its higher daily limit."""
        s = self.settings
        own = dict(devid=s.get("SS_DEVID"), devpassword=s.get("SS_DEVPASSWORD"), softname="switch2bato") \
            if self.own_login() else {}
        return dict(**own, output="json", ssid=s.get("SS_USER"), sspassword=s.get("SS_PASSWORD"))

    def ask(self, page, **values):
        if self.own_login():
            return fetch_json(f"https://api.screenscraper.fr/api2/{page}?" + query(**self.login(), **values))
        if not RELAY:
            raise SiteError("it needs a developer login")
        return fetch_json(RELAY.rstrip("/") + f"{SS_RELAY_PATH}/{page}?" + query(**self.login(), **values),
                          headers=SS_MARK)

    def system(self):
        """ScreenScraper's number for the Switch 2, from its list of systems."""
        if self.number is None:
            answer = self.ask("systemesListe.php")
            self.number = 0
            for item in (answer.get("response") or {}).get("systemes") or []:
                names = item.get("noms") or {} if isinstance(item, dict) else {}
                values = [v for v in names.values() if isinstance(v, str)] if isinstance(names, dict) else []
                values += [part for v in values for part in v.split(",")]
                if is_switch2(*values):
                    self.number = item.get("id") or 0
                    break
        if not self.number:
            raise SiteError("it does not list the Switch 2 yet")
        return self.number

    def by_region(self, items, key="region", wanted=("wor", "us", "ss", "eu", "uk", "jp")):
        items = [item for item in items or [] if isinstance(item, dict)]
        rank = {name: index for index, name in enumerate(wanted)}
        return sorted(items, key=lambda item: rank.get(item.get(key), len(rank)))

    def find(self, title):
        answer = self.ask("jeuRecherche.php", systemeid=self.system(), recherche=words_to_search(title))
        time.sleep(1)
        games = [g for g in (answer.get("response") or {}).get("jeux") or [] if isinstance(g, dict) and g.get("noms")]
        return best(title, [([n.get("text", "") for n in g["noms"]], self.read(g)) for g in games])

    def read(self, game):
        def text(value):
            return html.unescape((value or {}).get("text") or "") if isinstance(value, dict) else ""

        def first(items, key="region", wanted=None):
            ranked = self.by_region(items, key, wanted) if wanted else self.by_region(items, key)
            return text(ranked[0]) if ranked else ""

        english = ("en", "us", "wor")
        genres = [first(genre.get("noms"), "langue", english) for genre in game.get("genres") or []]
        found = {"desc": first(game.get("synopsis"), "langue", english), "rating": share(text(game.get("note")), 20),
                 "releasedate": date(first(game.get("dates"))), "developer": text(game.get("developpeur")),
                 "publisher": text(game.get("editeur")), "genre": ", ".join(g for g in genres if g),
                 "players": text(game.get("joueurs"))}
        # ScreenScraper's genre numbers are EmulationStation's own
        numbers = [str(g["id"]) for g in game.get("genres") or [] if isinstance(g, dict) and str(g.get("id", "")).isdigit()]
        if numbers:
            found["genres"] = ",".join(dict.fromkeys(numbers))
        media = self.by_region(game.get("medias"))
        found["pictures"] = []
        for name, types in (("screenshot", ("ss",)), ("box", ("box-2D",)), ("boxback", ("box-2D-back",)),
                            ("box3d", ("box-3D",)), ("logo", ("wheel-hd", "wheel")), ("fanart", ("fanart",)),
                            ("titleshot", ("sstitle",)), ("disc", ("support-2D", "support-texture")),
                            ("video", ("video-normalized", "video")), ("manual", ("manuel",))):
            urls = list(dict.fromkeys(m["url"] for kind in types for m in media if m.get("type") == kind and m.get("url")))
            found["pictures"] += [(name, url) for url in urls[:1 if name in FILES else PER_KIND]]
        return found


class LaunchBox:
    """LaunchBox has no search service. Its whole database is one download, of which only the Switch 2 is kept."""
    KINDS = {"Box - Front": "box", "Box - Front - Reconstructed": "box", "Fanart - Box - Front": "box",
             "Box - Back": "boxback", "Box - Back - Reconstructed": "boxback", "Box - 3D": "box3d",
             "Screenshot - Gameplay": "screenshot", "Screenshot - Game Title": "titleshot",
             "Clear Logo": "logo", "Fanart - Background": "fanart", "Disc": "disc"}

    def __init__(self, settings, report, folder):
        self.report, self.index = report, folder / "launchbox-switch2.json"
        self.games = None

    def load(self):
        fresh = self.index.is_file() and time.time() - self.index.stat().st_mtime < 14 * 86400
        if not fresh:
            try:
                self.build()
            except (SiteError, OSError, zipfile.BadZipFile, ET.ParseError, KeyError) as error:
                if not self.index.is_file():
                    raise error if isinstance(error, SiteError) else SiteError(
                        "its database could not be read") from None
        self.games = json.loads(self.index.read_text(encoding="utf-8"))

    def build(self):
        archive = self.index.with_suffix(".zip")
        self.report.message("Downloading the LaunchBox database (about 110 MB, only every two weeks)")
        try:
            download("https://gamesdb.launchbox-app.com/Metadata.zip", archive, self.report)
            self.report.message("Looking up Switch 2 games in the LaunchBox database")
            games = {}
            with zipfile.ZipFile(archive) as bundle:
                for item in self.records(bundle, {"Game"}):
                    if is_switch2(item.get("Platform")) and item.get("DatabaseID"):
                        games[item["DatabaseID"]] = {
                            "names": [item.get("Name", "")], "desc": item.get("Overview", ""),
                            "rating": share(item.get("CommunityRating"), 5),
                            "releasedate": date(item.get("ReleaseDate") or item.get("ReleaseYear")),
                            "developer": item.get("Developer", ""), "publisher": item.get("Publisher", ""),
                            "genre": item.get("Genres", "").replace(";", ", ").replace(",  ", ", "),
                            "players": item.get("MaxPlayers", ""), "pictures": {}}
                order = list(self.KINDS)
                for item in self.records(bundle, {"GameAlternateName", "GameImage"}):
                    game = games.get(item.get("DatabaseID"))
                    if game is None:
                        continue
                    if item.get("AlternateName"):
                        game["names"].append(item["AlternateName"])
                    kind = self.KINDS.get(item.get("Type"))
                    if kind and item.get("FileName"):
                        region = {"World": 0, "North America": 1, "": 2, "Europe": 3}.get(item.get("Region", ""), 4)
                        rank = [order.index(item["Type"]), region]
                        game["pictures"].setdefault(kind, []).append([rank, item["FileName"]])
        finally:
            archive.unlink(missing_ok=True)
        if not games:
            raise SiteError("its database holds no Switch 2 games yet")
        temporary = self.index.with_suffix(".new")
        temporary.write_text(json.dumps(list(games.values())), encoding="utf-8")
        os.replace(temporary, self.index)

    def records(self, bundle, wanted):
        with bundle.open("Metadata.xml") as file:
            events = ET.iterparse(file, events=("start", "end"))
            root, depth = next(events)[1], 0
            for number, (event, item) in enumerate(events):
                if number % 200_000 == 0:
                    self.report.check()
                depth += 1 if event == "start" else -1
                if event == "end" and depth == 0:
                    if item.tag in wanted:
                        yield {child.tag: (child.text or "").strip() for child in item}
                    root.clear()

    def find(self, title):
        if self.games is None:
            self.load()
        game = best(title, [(g["names"], g) for g in self.games])
        if game is None:
            return None
        found = {name: game.get(name, "") for name in DETAILS}
        found["pictures"] = [(kind, "https://images.launchbox-app.com/" + urllib.parse.quote(name))
                             for kind, items in game["pictures"].items()
                             for _, name in sorted(items)[:PER_KIND]]
        return found


class IGDB:
    def __init__(self, settings, report, folder):
        self.settings, self.token, self.number = settings, None, None

    def own_login(self):
        return bool(self.settings.get("IGDB_ID") and self.settings.get("IGDB_SECRET"))

    def ask(self, path, body):
        if not self.own_login():
            return relay_ask("igdb", path, body=body)
        s = self.settings
        return fetch_json(f"https://api.igdb.com/v4/{path}", data=body.encode(),
                          headers={"Client-ID": s.get("IGDB_ID"), "Authorization": f"Bearer {self.token}",
                                   "Accept": "application/json", "Content-Type": "text/plain"})

    def find(self, title):
        s = self.settings
        if self.token is None and self.own_login():
            answer = fetch_json("https://id.twitch.tv/oauth2/token", data=query(
                client_id=s.get("IGDB_ID"), client_secret=s.get("IGDB_SECRET"), grant_type="client_credentials").encode())
            self.token = answer.get("access_token") or ""
            if not self.token:
                raise SiteError("the login was refused")
        if self.number is None:
            found = self.ask("platforms", 'fields id, name, abbreviation, alternative_name; search "switch 2"; limit 20;')
            self.number = next((p["id"] for p in found if isinstance(p, dict) and p.get("id") and is_switch2(
                p.get("name"), p.get("abbreviation"), p.get("alternative_name"))), 0) if isinstance(found, list) else 0
        if not self.number:
            raise SiteError("it does not list the Switch 2 yet")
        words = words_to_search(title).replace("\\", " ").replace('"', " ")
        fields = ("fields name, alternative_names.name, summary, aggregated_rating, rating, genres.name, "
                  "release_dates.date, release_dates.platform, cover.image_id, screenshots.image_id, artworks.image_id, "
                  "involved_companies.developer, involved_companies.publisher, involved_companies.company.name, "
                  "multiplayer_modes.offlinemax;")
        answer = self.ask("games", f'{fields} search "{words}"; where platforms = ({self.number}); limit 20;')
        time.sleep(0.3)
        games = [g for g in answer if isinstance(g, dict) and g.get("name")] if isinstance(answer, list) else []
        return best(title, [([g["name"], *(n.get("name", "") for n in g.get("alternative_names") or [])], self.read(g))
                            for g in games])

    def read(self, game):
        def pictures(kind, items, size):
            names = [i["image_id"] for i in items or [] if isinstance(i, dict) and i.get("image_id")]
            return [(kind, f"https://images.igdb.com/igdb/image/upload/{size}/{name}.jpg") for name in names[:PER_KIND]]

        def companies(role):
            return ", ".join(c["company"]["name"] for c in game.get("involved_companies") or []
                             if c.get(role) and (c.get("company") or {}).get("name"))

        dates = [d["date"] for d in game.get("release_dates") or [] if d.get("platform") == self.number and d.get("date")]
        most = max((m.get("offlinemax") or 0 for m in game.get("multiplayer_modes") or []), default=0)
        return {"desc": game.get("summary", ""), "rating": share(game.get("aggregated_rating") or game.get("rating"), 100),
                "releasedate": time.strftime("%Y%m%dT000000", time.gmtime(min(dates))) if dates else "",
                "developer": companies("developer"), "publisher": companies("publisher"),
                "genre": ", ".join(g["name"] for g in game.get("genres") or [] if g.get("name")),
                "players": f"1-{most}" if most > 1 else "",
                "pictures": pictures("box", [game.get("cover")], "t_cover_big_2x")
                + pictures("screenshot", game.get("screenshots"), "t_1080p")
                + pictures("fanart", game.get("artworks"), "t_1080p")}


class TheGamesDB:
    def __init__(self, settings, report, folder):
        self.key, self.number = settings.get("TGDB_KEY"), None

    def platform(self):
        if self.number is None:
            items = (self.ask("Platforms").get("data") or {}).get("platforms") or {}
            items = items.values() if isinstance(items, dict) else items
            self.number = next((p["id"] for p in items if isinstance(p, dict) and p.get("id") and is_switch2(
                p.get("name"), p.get("alias"))), 0)
        if not self.number:
            raise SiteError("it does not list the Switch 2 yet")
        return self.number

    def ask(self, path, **values):
        answer = (fetch_json(f"https://api.thegamesdb.net/v1/{path}?" + query(apikey=self.key, **values)) if self.key
                  else relay_ask("thegamesdb", path, values))
        time.sleep(0.5)
        return answer if isinstance(answer, dict) else {}

    def find(self, title):
        answer = self.ask("Games/ByGameName", name=words_to_search(title), fields="players,overview,rating,alternates",
                          include="boxart", **{"filter[platform]": self.platform()})
        games = [g for g in (answer.get("data") or {}).get("games") or [] if g.get("game_title")]
        game = best(title, [([g["game_title"], *(g.get("alternates") or [])], g) for g in games])
        if game is None:
            return None
        number = str(game["id"])
        found = {"desc": game.get("overview") or "", "releasedate": date(game.get("release_date")),
                 "players": str(game.get("players") or ""), "pictures": []}
        boxart = (answer.get("include") or {}).get("boxart") or {}
        self.pictures(found, boxart.get("base_url"), (boxart.get("data") or {}).get(number))
        more = (self.ask("Games/Images", games_id=number).get("data") or {})
        self.pictures(found, more.get("base_url"), (more.get("images") or {}).get(number))
        return found

    @staticmethod
    def pictures(found, bases, items):
        base = (bases or {}).get("original") or (bases or {}).get("large") or ""
        kinds = {"screenshot": "screenshot", "clearlogo": "logo", "fanart": "fanart", "titlescreen": "titleshot"}
        for item in items or [] if base else []:
            if item.get("type") == "boxart":
                kind = {"front": "box", "back": "boxback"}.get(item.get("side"))
            else:
                kind = kinds.get(item.get("type"))
            address = base + urllib.parse.quote(item["filename"]) if item.get("filename") else ""
            already = [url for k, url in found["pictures"] if k == kind]
            if kind and address and address not in already and len(already) < PER_KIND:
                found["pictures"].append((kind, address))


class SteamGridDB:
    """Covers, wide backgrounds and logos made by its community. It is not sorted by console, so the name has to
    match exactly as the other sites' do."""
    API = "https://www.steamgriddb.com/api/v2/"

    def __init__(self, settings, report, folder):
        self.headers = {"Authorization": f"Bearer {settings.get('SGDB_KEY')}"}

    def ask(self, path):
        answer = fetch_json(self.API + path, headers=self.headers)
        time.sleep(0.3)
        return [item for item in (answer.get("data") or []) if isinstance(item, dict)] if isinstance(answer, dict) \
            else []

    def find(self, title):
        games = self.ask("search/autocomplete/" + urllib.parse.quote(words_to_search(title), safe=""))
        game = best(title, [([g.get("name", "")], g) for g in games if g.get("id")])
        if game is None:
            return None
        number, pictures = game["id"], []
        for kind, path in (("box", f"grids/game/{number}?dimensions=600x900,342x482,660x930"),
                           ("fanart", f"heroes/game/{number}"), ("logo", f"logos/game/{number}")):
            with contextlib.suppress(SiteError):
                pictures += [(kind, item["url"]) for item in self.ask(path)[:PER_KIND] if item.get("url")]
        return {"pictures": pictures}


class RAWG:
    """Details, backgrounds and screenshots. Its terms ask for a link to rawg.io where its data is used."""
    API = "https://api.rawg.io/api/"

    def __init__(self, settings, report, folder):
        self.key, self.number = settings.get("RAWG_KEY"), None

    def platform(self):
        if self.number is None:
            self.number = 0
            for page in (1, 2, 3):
                answer = self.ask("platforms", page_size=40, page=page)
                found = next((p["id"] for p in answer.get("results") or [] if isinstance(p, dict) and p.get("id")
                              and is_switch2(p.get("name"), p.get("slug", "").replace("-", " "))), 0)
                if found or not answer.get("next"):
                    self.number = found
                    break
        if not self.number:
            raise SiteError("it does not list the Switch 2 yet")
        return self.number

    def ask(self, path, **values):
        answer = (fetch_json(self.API + path + "?" + query(key=self.key, **values)) if self.key
                  else relay_ask("rawg", path, values))
        time.sleep(0.3)
        return answer if isinstance(answer, dict) else {}

    def find(self, title):
        games = self.ask("games", search=words_to_search(title), platforms=self.platform(), page_size=20).get("results") or []
        game = best(title, [([g.get("name", "")], g) for g in games if isinstance(g, dict) and g.get("id")])
        if game is None:
            return None
        more = self.ask(f"games/{game['id']}")
        shots = self.ask(f"games/{game['id']}/screenshots").get("results") or []

        def names(items):
            return ", ".join(i["name"] for i in items or [] if isinstance(i, dict) and i.get("name"))

        pictures = [("fanart", url) for url in (game.get("background_image"), more.get("background_image_additional"))
                    if url]
        pictures += [("screenshot", s["image"]) for s in shots[:PER_KIND] if isinstance(s, dict) and s.get("image")]
        return {"desc": more.get("description_raw") or "", "rating": share(game.get("rating"), 5),
                "releasedate": date(game.get("released")), "developer": names(more.get("developers")),
                "publisher": names(more.get("publishers")), "genre": names(game.get("genres")),
                "pictures": pictures}


class GiantBomb:
    API = "https://www.giantbomb.com/api/"

    def __init__(self, settings, report, folder):
        self.key = settings.get("GB_KEY")

    def ask(self, path, **values):
        answer = fetch_json(self.API + path + "?" + query(api_key=self.key, format="json", **values))
        time.sleep(1)  # Giant Bomb asks for no more than about one request a second
        if isinstance(answer, dict) and answer.get("status_code") == 100:
            raise SiteError("the login was refused")
        return answer if isinstance(answer, dict) else {}

    def find(self, title):
        found = self.ask("search/", query=words_to_search(title), resources="game", limit=20,
                         field_list="guid,name,aliases,platforms").get("results") or []
        on_switch2 = [g for g in found if isinstance(g, dict) and g.get("guid") and any(
            isinstance(p, dict) and is_switch2(p.get("abbreviation"), p.get("name")) for p in g.get("platforms") or [])]
        game = best(title, [([g.get("name", ""), *(g.get("aliases") or "").splitlines()], g) for g in on_switch2])
        if game is None:
            return None
        more = self.ask(f"game/{game['guid']}/", field_list="deck,developers,publishers,genres,image,images,"
                        "original_release_date").get("results") or {}

        def names(items):
            return ", ".join(i["name"] for i in items or [] if isinstance(i, dict) and i.get("name"))

        pictures = [("box", (more.get("image") or {}).get("original_url"))]
        pictures += [("screenshot", i.get("original")) for i in (more.get("images") or [])[:PER_KIND]
                     if isinstance(i, dict)]
        return {"desc": more.get("deck") or "", "releasedate": date(more.get("original_release_date")),
                "developer": names(more.get("developers")), "publisher": names(more.get("publishers")),
                "genre": names(more.get("genres")), "pictures": [(k, url) for k, url in pictures if url]}


class MobyGames:
    """Covers (front and back) and screenshots. Its key is paid; it allows one request a second."""
    API = "https://api.mobygames.com/v1/"

    def __init__(self, settings, report, folder):
        self.key, self.switch2 = settings.get("MOBY_KEY"), None

    def ask(self, path, **values):
        answer = fetch_json(self.API + path + "?" + query(api_key=self.key, **values))
        time.sleep(1.1)
        return answer if isinstance(answer, dict) else {}

    def find(self, title):
        if self.switch2 is None:
            # its number for the Switch 2, from its own list
            self.switch2 = next((p["platform_id"] for p in self.ask("platforms").get("platforms") or []
                                 if is_switch2(p.get("platform_name"))), 0)
        if not self.switch2:
            raise SiteError("it does not list the Switch 2 yet")
        games = self.ask("games", title=words_to_search(title), platform=self.switch2, format="normal").get("games") or []
        game = best(title, [([g.get("title", ""), *(a.get("title", "") for a in g.get("alternate_titles") or [])], g)
                            for g in games if isinstance(g, dict) and g.get("game_id")])
        if game is None:
            return None
        number, pictures = game["game_id"], []
        with contextlib.suppress(SiteError):
            for group in self.ask(f"games/{number}/platforms/{self.switch2}/covers").get("cover_groups") or []:
                for cover in group.get("covers") or []:
                    kind = {"Front Cover": "box", "Back Cover": "boxback", "Media": "disc"}.get(cover.get("scan_of"))
                    if kind and cover.get("image"):
                        pictures.append((kind, cover["image"]))
        with contextlib.suppress(SiteError):
            pictures += [("screenshot", s["image"]) for s in (self.ask(
                f"games/{number}/platforms/{self.switch2}/screenshots").get("screenshots") or [])[:PER_KIND]
                if s.get("image")]
        genres = ", ".join(g["genre_name"] for g in game.get("genres") or [] if g.get("genre_name"))
        description = re.sub(r"<[^>]+>", "", html.unescape(game.get("description") or ""))
        return {"desc": description.strip(), "rating": share(game.get("moby_score"), 10), "genre": genres,
                "pictures": pictures}


RELAY = ""  # set by the add-on: the relay that hands out the private artwork repository
RELAY_PATH = "/switch2/artwork"  # where the relay serves the Switch 2 artwork (PS5 on Batocera's is /artwork)
RELAY_MARK = {"X-Switch2-Batocera": "artwork-1"}  # the relay gives artwork only to requests that carry it
# ScreenScraper through the relay, which adds the add-on's developer login (kept only on the relay), for anyone
# who has not entered a developer login of their own. Its pictures come through the relay too, because
# ScreenScraper puts the developer login in every picture address.
SS_RELAY_PATH = "/switch2/screenscraper"
SS_MARK = {"X-Switch2-Batocera": "screenscraper-1"}
# IGDB, TheGamesDB and RAWG through the relay too, with the add-on's keys (kept only on the relay), for anyone who
# has not entered a key of their own; a key of their own always goes to the site directly
RELAY_SITES = {"igdb": ("IGDB_ID", "IGDB_SECRET"), "thegamesdb": ("TGDB_KEY",), "rawg": ("RAWG_KEY",)}


def relay_ask(site, path, values=None, body=None):
    """Asks a site through the relay: GET with values, or POST with body (IGDB)."""
    if not RELAY:
        raise SiteError("it needs a key")
    address = RELAY.rstrip("/") + f"/switch2/{site}/{path}" + (f"?{query(**values)}" if values else "")
    headers = {"X-Switch2-Batocera": f"{site}-1"}
    if body is not None:
        headers["Content-Type"] = "text/plain"
    return fetch_json(address, data=body.encode() if body is not None else None, headers=headers)


class Switch2Bato:
    """The add-on's own artwork (rmach89/switch2artwork), from its private repository through the relay: a folder
    per game, named after its title (Mario Kart World) or its title ID (0100F4C01A1E6000), with files named after
    the kind of picture (box.png, fanart.jpg, screenshot-2.jpg, video.mp4). A title ID folder is matched by ID (a
    game's update or add-on ID finds it too); a title folder by name, as the other sites' names are."""
    KINDS = {"box", "boxback", "box3d", "logo", "fanart", "screenshot", "titleshot", "disc", "video"}

    def __init__(self, settings, report, folder):
        self.record, self.files = Path(folder) / "switch2bato-artwork.json", None

    def load(self):
        """The list of pictures, asked once a run; an unchanged list is not sent again."""
        if not RELAY.startswith("https://"):
            raise SiteError("it is not set up yet")
        try:
            saved = json.loads(self.record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        headers = {"User-Agent": AGENT, **RELAY_MARK}
        if saved.get("etag"):
            headers["If-None-Match"] = saved["etag"]
        request = urllib.request.Request(RELAY.rstrip("/") + RELAY_PATH + "/list", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                saved = {"etag": response.headers.get("ETag", ""), "files": json.load(response).get("files", [])}
                with contextlib.suppress(OSError):
                    self.record.write_text(json.dumps(saved), encoding="utf-8")
        except urllib.error.HTTPError as error:
            if error.code != 304 and "files" not in saved:
                raise SiteError("it could not be reached") from None
        except (OSError, ValueError, AttributeError):
            if "files" not in saved:
                raise SiteError("it could not be reached") from None
        self.files = [path for path in saved.get("files", []) if isinstance(path, str)]

    def find(self, title, title_id=""):
        if self.files is None:
            self.load()
        folders = {}
        for path in sorted(self.files):
            folder, _, name = path.partition("/")
            stem, dot, extension = name.rpartition(".")
            kind = stem.split("-")[0].lower()
            wanted = ("mp4",) if kind == "video" else ("png", "jpg", "jpeg", "webp")
            if "/" not in name and dot and kind in self.KINDS and extension.lower() in wanted:
                folders.setdefault(folder, []).append((kind, path))
        # a folder named by title ID is always right; one named by title is matched like the other sites' names
        chosen = next((f for f in folders if title_id and same_title_id(f, title_id)), None)
        if chosen is None:
            named = [([f], f) for f in folders if not re.fullmatch(r"[0-9A-Fa-f]{16}", f)]
            chosen = best(title, named) if named else None
        if chosen is None:
            return None
        return {"pictures": [(kind, RELAY.rstrip("/") + RELAY_PATH + "/file/" + urllib.parse.quote(path, safe="/"))
                             for kind, path in folders[chosen]]}


CLASSES = {"switch2bato": Switch2Bato, "screenscraper": ScreenScraper, "launchbox": LaunchBox, "igdb": IGDB, "thegamesdb": TheGamesDB,
           "steamgriddb": SteamGridDB, "rawg": RAWG, "giantbomb": GiantBomb, "mobygames": MobyGames}


# ----------------------------------------------------------------- downloads

def download(url, target, report):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, open(target, "wb") as file:
            while chunk := response.read(1024 * 1024):
                report.check()
                file.write(chunk)
    except OSError:
        raise SiteError("its database could not be downloaded") from None


def save_media(url, folder, stem):
    """Saves a picture or video under a name that fits what it really is. Returns the file name, or ''."""
    if url.startswith("file://"):
        # a picture from the game's own folder
        try:
            body = Path(urllib.parse.unquote(urllib.parse.urlparse(url).path)).read_bytes()[:MAX_PICTURE + 1]
        except OSError:
            raise SiteError("not found") from None
    else:
        relay = RELAY.rstrip("/")
        mark = (RELAY_MARK if RELAY and url.startswith(relay + RELAY_PATH + "/")
                else SS_MARK if RELAY and url.startswith(relay + SS_RELAY_PATH + "/") else None)
        body = fetch(url, headers=mark, limit=MAX_VIDEO if stem.endswith(("-video", "-manual")) else MAX_PICTURE,
                     timeout=90)
    extension = (".png" if body.startswith(b"\x89PNG") else ".jpg" if body.startswith(b"\xff\xd8\xff")
                 else ".webp" if body[:4] == b"RIFF" and body[8:12] == b"WEBP" else ".mp4" if body[4:8] == b"ftyp"
                 else ".pdf" if body.startswith(b"%PDF") else "")
    if not extension or (extension == ".mp4") != stem.endswith("-video") or (extension == ".pdf") != stem.endswith(
            "-manual"):
        return ""
    folder.mkdir(parents=True, exist_ok=True)
    for old in (".png", ".jpg", ".webp", ".mp4", ".pdf"):
        (folder / f"{stem}{old}").unlink(missing_ok=True)
    (folder / f"{stem}{extension}").write_bytes(body)
    return f"{stem}{extension}"


def store_media(path, folder, stem):
    """Puts a picture that was already downloaded in place. Returns the file name."""
    folder.mkdir(parents=True, exist_ok=True)
    for old in (".png", ".jpg", ".webp", ".mp4"):
        (folder / f"{stem}{old}").unlink(missing_ok=True)
    shutil.copyfile(path, folder / f"{stem}{path.suffix}")
    return f"{stem}{path.suffix}"


class Scraper:
    def __init__(self, settings, report, folder):
        self.folder = Path(folder)
        self.sites = {name: CLASSES[name](settings, report, folder) for name in settings.order()}
        self.videos = settings.get("VIDEOS", "no") == "yes"
        self.slots = slots(settings.get("BOX", "front"))
        self.report, self.problems = report, {}

    def look_up(self, title, title_id=""):
        """Everything the sites know: {field: [values in site order], "pictures": [{site, kind, url}]},
        and the sites that knew the game."""
        found, sources = {"pictures": []}, []
        for number, (name, site) in enumerate(self.sites.items()):
            if name in self.problems:
                continue
            self.report.check()
            self.report.percent(100 * number / max(1, len(self.sites)))
            self.report.message(f"{title}: asking {SITES[name]}")
            try:
                result = site.find(title, title_id) if name == "switch2bato" else site.find(title)
            except SiteError as error:
                if str(error) != "not found":
                    self.problems[name] = str(error)
                continue
            except (KeyError, TypeError, AttributeError, ValueError):
                self.problems[name] = "the site gave an answer that could not be read"
                continue
            if result:
                sources.append(SITES[name])
                for kind, url in result.pop("pictures", []):
                    if url:
                        found["pictures"].append({"site": SITES[name], "kind": kind, "url": url})
                for key, value in result.items():
                    if value:
                        found.setdefault(key, []).append(value)
        if "genres" not in found and found.get("genre"):
            ids = genre_ids(found["genre"][0])
            if ids:
                found["genres"] = [ids]
        return found, sources

    def offers(self, found):
        """[(slot, picture)] in slot order, each picture once per slot."""
        offers = []
        for slot in self.slots:
            if slot[0] == "video" and not self.videos:
                continue
            seen = set()
            for kind in slot[2]:  # screenshots before box art for the picture
                for picture in found.get("pictures", []):
                    if picture["kind"] == kind and picture["url"] not in seen:
                        seen.add(picture["url"])
                        offers.append((slot, picture))
        return offers

    def media(self, found, roms, stem, title, choose=None, current=None, mixes=()):
        """Downloads the artwork. With choose, every picture the sites have is shown first, and only the chosen
        ones are kept; artwork the game already has stays unless something else is chosen for its place.
        mixes: [(template name, its sample picture)] offered as the combined picture, the default first; the one
        chosen comes back as "_mix" ("none" for none).
        Returns {gamelist field: path} for the places that changed, or None when the game was skipped."""
        offers = self.offers(found)
        if choose is None:
            saved = {}
            for slot, picture in offers:
                if slot[0] in saved:
                    continue
                self.report.check()
                self.report.message(f"{title}: downloading {slot[1].lower()}")
                with contextlib.suppress(SiteError):
                    name = save_media(picture["url"], roms / media_folder(slot[0]), f"{stem}-{slot[3]}")
                    if name:
                        saved[slot[0]] = f"./{media_folder(slot[0])}/{name}"
            return saved
        work = Path(tempfile.mkdtemp(prefix=".artwork-", dir=self.folder))
        try:
            files, choices = {}, []
            for slot in self.slots:
                keep = current and current.get(slot[0])
                # with 3D boxes chosen, a 3D box comes before the box the game has now, so it is the one ticked
                prefer_3d = slot[0] == "thumbnail" and slot[2][0] == "box3d" and any(
                    p["kind"] == "box3d" for s_, p in offers if s_ is slot)
                if keep and not prefer_3d:
                    choices.append({"field": slot[0], "label": slot[1], "site": "Keep the current one",
                                    "file": current[slot[0]], "url": ""})
                for offer_slot, picture in offers:
                    if offer_slot is not slot:
                        continue
                    url = picture["url"]
                    if slot[0] not in FILES and url not in files:
                        self.report.check()
                        self.report.message(f"{title}: getting {picture['site']} pictures to choose from")
                        try:
                            name = save_media(url, work, str(len(files)))
                        except SiteError:
                            name = ""
                        files[url] = work / name if name else None
                    if slot[0] in FILES or files.get(url):
                        choices.append({"field": slot[0], "label": slot[1], "site": picture["site"],
                                        "file": str(files[url]) if slot[0] not in FILES else "", "url": url})
                if keep and prefer_3d:
                    choices.append({"field": slot[0], "label": slot[1], "site": "Keep the current one",
                                    "file": current[slot[0]], "url": ""})
            for name, picture in mixes:
                choices.append({"field": "mix", "label": "Combined picture", "site": name,
                                "file": str(picture or ""), "url": "", "mix": name})
            if mixes:
                if current and current.get("mix"):
                    choices.append({"field": "mix", "label": "Combined picture", "site": "Keep the current one",
                                    "file": current["mix"], "url": ""})
                choices.append({"field": "mix", "label": "Combined picture", "site": "None", "file": "",
                                "url": "", "mix": "none"})
            if not choices:
                return {}
            chosen = choose(title, choices)
            if chosen is None:
                return None
            saved, done = {}, set()
            for index in sorted(chosen):
                choice = choices[index]
                if choice["field"] in done:
                    continue  # one per place: the first ticked
                done.add(choice["field"])
                if choice.get("mix"):
                    saved["_mix"] = choice["mix"]
                    continue
                if not choice["url"]:
                    continue  # kept as it is
                slot = next(slot for slot in self.slots if slot[0] == choice["field"])
                folder = media_folder(slot[0])
                self.report.check()
                self.report.message(f"{title}: saving {slot[1].lower()} from {choice['site']}")
                try:
                    if choice["file"]:
                        name = store_media(Path(choice["file"]), roms / folder, f"{stem}-{slot[3]}")
                    else:
                        name = save_media(choice["url"], roms / folder, f"{stem}-{slot[3]}")
                except (SiteError, OSError):
                    continue
                if name:
                    saved[slot[0]] = f"./{folder}/{name}"
            return saved
        finally:
            shutil.rmtree(work, ignore_errors=True)
