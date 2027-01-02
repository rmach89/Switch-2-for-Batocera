<p align="center">
  <img src="system/add-ons/Switch2/assets/switch2.png" alt="Switch 2 for Batocera" width="420">
</p>

<h1 align="center">Switch 2 for Batocera</h1>

<p align="center">
  Adds a <b>Nintendo Switch 2</b> system to Batocera's EmulationStation, running the
  <b>Eglantine</b> and <b>Lichii</b> emulators (plus the <b>PokeDinner</b>, <b>Orchid</b>, <b>Fritchii</b>, <b>Eden NX2</b> and <b>Hortensia</b> forks),
  started through Batocera's own launcher, with per-game settings, automatic controllers, saves in
  <code>/userdata/saves</code>, its own artwork scraper, and <b>Switch 2 Manager</b> for updates and settings.
</p>

<p align="center">
  <img src="system/add-ons/Switch2/assets/icon-eglantine.png" alt="Eglantine" width="64">
  &nbsp;&nbsp;&nbsp;
  <img src="system/add-ons/Switch2/assets/icon-lichii.png" alt="Lichii" width="64">
  &nbsp;&nbsp;&nbsp;
  <img src="system/add-ons/Switch2/assets/icon-manager.png" alt="Switch 2 Manager" width="64">
</p>

> [!IMPORTANT]
> Switch 2 emulation is very new and experimental. Expect glitches, crashes and games that don't boot.
> This package includes **no games, keys or firmware**; use only files dumped from a console you own.

> [!NOTE]
> The images below are mockups made to illustrate the add-on. Your theme, fonts and the other apps in your F1 menu will look different.

## What you get

**A Nintendo Switch 2 system in EmulationStation**, with its logo and background linked into every installed theme,
and artwork for your games from the add-on's own scraper.

![EmulationStation system screen](docs/images/es-system.png)

**Integrated like Batocera's own systems**: games start through Batocera's launcher, so **Hotkey + Start** exits,
your controllers are set up automatically, and saves go to `/userdata/saves/switch2`. Pick the emulator and build,
resolution, graphics API, console mode, controllers and Batocera's power and video options for each game, or for all
of them.

![Advanced game options](docs/images/es-options.png)

**F1 menu shortcuts** for Eglantine, Lichii and Switch 2 Manager.

![F1 Applications menu](docs/images/f1.png)

**Switch 2 Manager**: artwork, updates, a computer check, logs, shader caches and settings in one window that works
with a controller.

![Switch 2 Manager](docs/images/manager.png)

Clicking Eglantine or Lichii asks which build to open, each with its own icon (taken from the build you installed):
Eglantine offers Standard, PGO, PokeDinner, Orchid, Orchid PGO and Eden NX2; Lichii offers Standard, PGO, Fritchii
and Hortensia PGO. Only the builds you've downloaded are listed, and if just one is installed it opens straight away.

![Build choosers](docs/images/chooser.png)

**Switch 2 Apps in EmulationStation**: a folder at the top of the Switch 2 list opens the emulators' windows and
Switch 2 Manager without leaving EmulationStation, each with its own case, logo and description. Unlike the F1 menu,
every emulator has its own entry: Eglantine, PokeDinner, Orchid, Eden NX2, Lichii, Fritchii and Hortensia. Only the
ones you've downloaded are shown, and Eglantine, Lichii and Orchid ask for Standard or PGO when you have both. The
controller works the chooser, the mouse pointer shows while a window is open, **Hotkey + Start** closes an emulator's window, and EmulationStation comes back when it
closes. Choose which entries show, or turn the folder off, in **Switch 2 Manager > Settings > Switch 2 Apps in
EmulationStation**.

![Switch 2 Apps](docs/images/apps.png)

## Emulator builds

| Build | Source | Saved as |
|---|---|---|
| Eglantine Standard | [Eglantine-Community/Eglantine](https://github.com/Eglantine-Community/Eglantine/releases) (formerly Djihads80/Eglantine) | `eglantine_standard.AppImage` |
| Eglantine PGO | [Eglantine-Community/Eglantine](https://github.com/Eglantine-Community/Eglantine/releases) | `eglantine_pgo.AppImage` |
| Eglantine PokeDinner | Franseven's PokeDinner fork on git.eden-emu.dev | `eglantine_pokedinner.AppImage` |
| Lichii Standard | [zortos293/Lichii](https://github.com/zortos293/Lichii/releases) | `lichii_standard.AppImage` |
| Lichii PGO | [zortos293/Lichii](https://github.com/zortos293/Lichii/releases) | `lichii_pgo.AppImage` |
| Orchid | [ishtiaq156/Orchid](https://github.com/ishtiaq156/Orchid/releases) (Eglantine fork with fixes ported from other forks, furthest along in Yoshi and the Mysterious Book). Orchid's own page, MythosOfs/Orchid, was taken down in December 2026; this copy builds the releases on GitHub's build service, and the official page is used again if it returns | `orchid_standard.AppImage` |
| Orchid PGO | [ishtiaq156/Orchid](https://github.com/ishtiaq156/Orchid/releases) | `orchid_pgo.AppImage` |
| Fritchii | [Frizti/Fritchii](https://github.com/Frizti/Fritchii/releases) (Lichii fork) | `fritchii.AppImage` |
| Eden NX2 | [eden-nx2/eden-nx2](https://github.com/eden-nx2/eden-nx2/releases) (Eden with Switch 2 support, continued from Eglantine and Lichii; built-in GameBanana mod store, Switch 2 Pro Controller over USB) | `eden_nx2.AppImage` |
| Hortensia PGO | [justr4mzi/hortensia](https://github.com/justr4mzi/hortensia/releases) (Lichii as of build 316, Nov 2026, with fixes from other forks merged in: frameskip, a Pokémon Pokopia photo fix, BC-250 memory tweaks; it has no standard Linux build) | `hortensia_pgo.AppImage` |

Builds are downloaded from those official release pages, never bundled here. PGO builds are usually the fastest.
Each emulator follows its newest builds by default, or only its releases if you choose
[stable](#updating). **New emulators come with Update everything**: when the add-on gains one (Eden NX2 and
Hortensia PGO were added in December 2026), the next update says which ones and asks first (see
[Updating](#updating)). On ARM (aarch64) Batocera, the ARM versions of Eglantine, Lichii, Eden NX2 and Hortensia PGO
are used; PokeDinner, Orchid and Fritchii have no ARM builds and are skipped there.

> [!NOTE]
> **Each emulator keeps its own folder** for keys, firmware and settings: `eglantine`, `lichii`, `orchid`,
> `fritchii`, `eden-nx2` and `hortensia` in `~/.config` and `~/.local/share`. Eglantine and Lichii used Eden's `eden`
> folder until late 2026 (Lichii until build 150). On the first start of Eglantine, Lichii, Hortensia or Eden NX2,
> the add-on brings your Eden data along (keys, firmware, saves, settings) before the emulator opens: from
> EmulationStation it copies it, and from F1 it asks (**Copy my Eden data**, **Start fresh**, or **Ask in the
> emulator**). Copying leaves the `eden` folder as it is. Orchid keeps using `eden` if you had it.
> The add-on finds the folder each build really uses, so ES settings and controllers always reach the right one.
> **Saves are shared**: every build except Fritchii keeps them in `/userdata/saves/switch2/eden`, so a game's saves
> follow it from one emulator to another; Fritchii's are in `/userdata/saves/switch2/fritchii`. A build that starts
> fresh needs your keys and firmware set up in it (F1 > Eglantine or Lichii, then the build). Fritchii's AppImage can
> also update itself.

<img src="docs/images/first-start.png" alt="First start: bring your Eden data along" width="600">

## Requirements

- Batocera on **x86_64** or **aarch64** with **glibc 2.39 or newer**. Both emulators' AppImages need it. Check with `getconf GNU_LIBC_VERSION` in the Batocera terminal. The add-on only detects glibc; it never changes system libraries.
- A Vulkan GPU (8 GB+ VRAM recommended) and 16 GB of RAM recommended.
- Your own game dumps, keys and firmware.
- Switch 2 Manager uses `yad` for its windows and Python's Pillow for pictures; both come with Batocera
  (**Check this computer** says if either is missing).

## Quick install (one command)

On Batocera (terminal or SSH), run:

```bash
curl -fsSL https://raw.githubusercontent.com/rmach89/Switch-2-for-Batocera/main/install.sh | bash
```

The installer downloads the package to a temporary folder and installs the add-on with all ten builds, with no
questions. (Earlier versions left a copy in `/userdata/Switch-2-for-Batocera`; updating removes it. Only
`--download-only` and `--menu` keep the package there.) Then:

1. Open **F1 > Applications > Eglantine** (or Lichii) once to install your keys and firmware.
2. Restart EmulationStation (*Main menu > Quit > Restart EmulationStation*) so the Nintendo Switch 2 system and its options appear.
3. Put your games in `/userdata/roms/switch2/`, then use **Switch 2 Manager > Get artwork and details for my games**.

Controllers need no setup: the ones configured in Batocera are used.

To install only some builds, add options after `bash -s --`:

```bash
curl -fsSL https://raw.githubusercontent.com/rmach89/Switch-2-for-Batocera/main/install.sh | bash -s -- --only pgo,lichii_pgo   # Eglantine PGO and Lichii PGO
curl -fsSL https://raw.githubusercontent.com/rmach89/Switch-2-for-Batocera/main/install.sh | bash -s -- --download-only         # fetch now, install later
```

After that, everything is in **F1 > Applications > Switch 2 Manager**: **Update everything** keeps the add-on and
emulators current (running the same command again also works).

<details>
<summary>If this repo is private</summary>

A private repo needs a **read-only GitHub token** for the download:

1. GitHub > **Settings > Developer settings > Personal access tokens > Fine-grained tokens > Generate new token**.
2. **Repository access:** *Only select repositories* > `Switch-2-for-Batocera`.
3. **Permissions:** *Repository permissions > Contents* > **Read-only**. Nothing else.

Then run this, replacing `NEW_TOKEN` (the leading space keeps it out of most shells' history):

```bash
 T=NEW_TOKEN; curl -fsSL -H "Authorization: Bearer $T" -H "Accept: application/vnd.github.raw" https://api.github.com/repos/rmach89/Switch-2-for-Batocera/contents/install.sh | GH_TOKEN=$T bash
```

The token is only used for the downloads and is never saved by the installer. Never post a token in an issue, chat or screenshot; if one is exposed, delete it on GitHub and make a new one.

</details>

## With BUA or SBUA

This add-on works beside [BUA](https://github.com/batocera-unofficial-addons/batocera-unofficial-addons) and
[SBUA](https://github.com/KevoBato/sbua) (Batocera Unofficial Add-Ons), and installs with the command above whether or
not you have either.

**If you have SBUA's own "Eglantine (Switch 2)" add-on**, the installer takes over from it, because both use the same
EmulationStation system and only one can be installed. Its keys, firmware, saves, emulator settings and installed
updates are copied to this add-on's emulators where they have none of their own, your emulator choices are kept, and
then its program files are removed. SBUA's copies of your data stay where they were
(`/userdata/bios/switch2`, `/userdata/saves/switch2`, `/userdata/system/configs/eglantine` and `lichii`).

- Don't use SBUA's **Uninstall** for its Switch 2 add-on afterwards: if you answer Yes to deleting your data, it deletes
  all of `/userdata/saves/switch2`, where this add-on's saves are too.
- If SBUA's Switch 2 add-on is installed again, or its uninstaller removes the Switch 2 system, **Switch 2 Manager >
  Update everything** puts this one back. **Check this computer** tells you when both are there.

**Installed from the BUA or SBUA app**, the add-on is updated and uninstalled there, so Switch 2 Manager leaves out
**Update everything** and **Uninstall Switch 2**. It still says when an update is available, and in which app. Updating
there updates the add-on and the emulators you have, and asks before downloading new ones. Running the install command
from this page instead brings both back to Switch 2 Manager.

<details>
<summary>Menu entry for the BUA and SBUA apps</summary>

The installer and uninstaller also run inside those apps: they ask only through the apps' own windows, report success or
failure, and let the app restart EmulationStation. This is the entry for `app/apps_x86.json` (BUA's category is
`Game Utilities`, SBUA's `Emulators`):

```json
{
  "name": "Switch 2 for Batocera",
  "description": "Nintendo Switch 2 system with Eglantine, Lichii and their forks, artwork scraper and manager.",
  "categories": ["Game Utilities"],
  "install": "curl -L https://raw.githubusercontent.com/rmach89/Switch-2-for-Batocera/main/install.sh | bash",
  "uninstall": "curl -Ls https://raw.githubusercontent.com/rmach89/Switch-2-for-Batocera/main/uninstall.sh | bash"
}
```

For the apps' updaters, the source to follow is this repo's branch (SBUA's `sources.json`:
`branch rmach89/Switch-2-for-Batocera@main`).

</details>

## Install from a zip

1. On this page, click **Code > Download ZIP** and copy the zip to Batocera (for example into `/userdata`).
2. Extract it. You get a folder named `Switch-2-for-Batocera-main`. Keep it as its **own folder**; don't move its contents straight into `/userdata` (the installer stops if you do).
3. Open a terminal (F1 > Applications > xterm, or SSH) and run:
   ```bash
   bash /userdata/Switch-2-for-Batocera-main/Install-Eglantine-Batocera-Compatibility.sh
   ```
4. It installs the add-on with all ten builds. Add `--only pgo,lichii_pgo` for just Eglantine PGO and Lichii PGO,
   or `--no-download` for the scripts only (Update everything downloads the emulators later).
5. Open **F1 > Applications > Eglantine** (or Lichii) once to install your keys and firmware.
6. Restart EmulationStation.

You don't need to keep the extracted folder afterwards.

### Boot service

Batocera rebuilds `/usr/share` at every boot. A small service, `/userdata/system/services/switch2`, symlinks the F1 shortcuts and the Switch 2 logo and background back into place at startup, then relinks the [theme artwork](#theme-artwork) in the background. Where a theme ships its own Switch 2 logo or background (Carbon does), the add-on's is used instead: built-in themes get theirs back from the system at the next boot after uninstalling, and in themes under `/userdata/themes` the original is kept as `*.switch2-orig` and restored on uninstall. It only creates links to files in `/userdata`, never copies into the system and never uses `batocera-save-overlay`. If the shortcuts or logo are missing after a reboot, turn on **switch2** in *Main menu > System settings > Services*.

## Switch 2 Manager

**F1 > Applications > Switch 2 Manager** opens one window for everything after installing. It works with a
controller as well as a mouse and keyboard: A goes ahead, B cancels, X closes, Y does the window's extra button,
L1/R1 move between parts of a window and Start (Plus) ticks a box. The front page shows the add-on's version,
whether an update is waiting, the default emulator, and how many games have no artwork yet. Long jobs show a red
progress bar with what's being done and how far along it is.

- **Get artwork and details for my games**: artwork, descriptions, dates and genres for the games you pick (see below).
- **Update everything**: the add-on, then every installed emulator build (see [Updating](#updating)).
- **Check this computer**: the compatibility check.
- **Show the last game log**: the end of `switch2-launch.log`.
- **Send a log to the developer** (also a button on the game log): sends your logs and this computer's details as
  an issue on this repo, through the same relay as the artwork, so no GitHub account is needed. You see everything
  before it's sent; logins, tokens and addresses are blanked first, because the issue is public. This is for problems
  with the add-on itself: installing, updating, Switch 2 Manager, artwork, the menus, or a game that doesn't start at
  all. Problems inside a game (crashes, speed, graphics) are up to the emulator and go on its own GitHub page.
- **Add Switch 2 artwork to my themes**: see [Theme artwork](#theme-artwork); use it after installing a new theme.
- **Clear shader cache**: deletes the shader caches of the games you pick (each emulator's, with their sizes), and
  if you ask, the graphics driver's own (Mesa or NVIDIA). Use it when a game shows glitches or stutters badly after
  an emulator update; the cache is rebuilt as you play.
- **Settings**: artwork sites and logins, combined picture style, default emulator, **emulator builds** (stable or
  nightly, per emulator), **controllers and microphone** (Switch 2 Joy-Con direct and microphone volume, both
  Lichii), **Switch 2 controllers, wireless** (experimental; shown when this computer has Bluetooth for it), **updates and DLC** (use the files in `/userdata/updates_dlc/switch2-content` without installing them; the same
  setting as UPDATES AND DLC in EmulationStation), emulator updates when a game starts, **Switch 2 Apps in
  EmulationStation** (which entries the folder shows), and window style (system, dark or light).
- **Uninstall Switch 2**: removes the add-on (see [Uninstall](#uninstall)).

**What a sent log leaves out**: console keys (`prod.keys` and `title.keys` are never read into it, and any key value in
a log becomes `[key]`), logins and tokens, IP, MAC and e-mail addresses, and user names, in the title as well as in the
text. You see everything before it is sent. If the relay can't take logs, the Manager says "Not available yet" before
you type anything. (Tests: `python3 tests/test_send_log.py path/to/ps5bato/relay/worker.js`.)

The send-log window also has an **Emulator bug reports** button. Lichii makes its own full report for problems
inside a game (Ctrl+F12 during the game, or *Help > Report a Bug*: one zip with logs, settings, a screenshot and
the frame); the button lists those zips and where each emulator takes reports.

## Artwork

Batocera's own scraper has no Switch 2 system, so the add-on has its own, ported from
[PS5 on Batocera](https://github.com/rmach89/ps5bato). It asks these sites in order and fills in what one doesn't have
from the next:

| Site | Login | What it gives |
|---|---|---|
| **Switch 2 for Batocera** | none | the add-on's own artwork collection: box, box back, logo, background, screenshot, game card, video |
| ScreenScraper | none (a free account of your own raises the daily limit) | everything, including videos and manuals |
| LaunchBox | none | details and artwork (downloads its database, about 110 MB, every two weeks) |
| IGDB | none (or your own Twitch developer ID) | details, cover, screenshots, artwork |
| TheGamesDB, RAWG | none (or your own key) | details and artwork |
| SteamGridDB, Giant Bomb | free key | details and artwork |
| MobyGames | paid key | covers and screenshots |

Logins go in **Settings > Artwork sites and logins** and stay on that Batocera. ScreenScraper and IGDB logins already
saved in EmulationStation's scraper settings are used too. Each site's Switch 2 listing is looked up by name, so a
site that hasn't added the Switch 2 yet is simply skipped.

Games are matched by title ID where the add-on's collection has one, and otherwise by name. The add-on reads the
title and title ID from a `.sw2` folder's own `control.nacp` or `exefs/main.npdm`, and from a file name such as
`Game [0100F4C01A1E6000].nsp`. Other names are tidied before searching (brackets, versions and "Nintendo Switch 2
Edition" are left out), and only a close match is used, never a guess. For one game you can edit the name to search
for. You can pick every picture yourself from all the sites' results, or let the first site fill each place.

**Combined pictures:** the game's picture in EmulationStation can be a combined picture drawn from its artwork: the
background, box, game card and logo with a Switch 2 in front. Two templates come with the add-on, **Nintendo Switch
2** and **Nintendo Switch 2 Zelda 40th Anniversary**; choose one (or none) in **Settings > Combined picture style**.
Templates use Skraper's mix format: add your own as a folder with `template.xml` and its pictures in
`/userdata/system/add-ons/Switch2/mix/`. Updates keep templates you added.

The artwork goes in `/userdata/roms/switch2/images` (and `videos`), and into `gamelist.xml`. It can also run
without the window: `python3 /userdata/system/add-ons/Switch2/switch2.py scrape` fetches artwork for every game
that has none.

## Games

Put games in `/userdata/roms/switch2/`. Supported:

| What | Name | Notes |
|---|---|---|
| Game folder | `Game Name.sw2` | an extracted game (see below); the folder itself must end in `.sw2` |
| Nintendo Submission Package | `Game Name.nsp` | one file |
| Game card dump | `Game Name.xci` | one file |
| Switch 2 package | `Game Name.nup` | one file |
| NX archive | `Game Name.nx` | one file; Fritchii can't open these, so a game set to it starts in Lichii |

Upper-case extensions (`.NSP`, `.XCI`...) work too. A title ID in square brackets in a file name, such as
`Mario Kart World [0100F4C01A1E6000].nsp`, helps the artwork scraper find the right game.

**Game folders** (`.sw2`) still launch this way: the add-on finds the game's `exefs/main` inside the folder and
starts the emulator with it. A folder can hold the base game and its updates:

```
/userdata/roms/switch2/
└── Mario Kart World.sw2/
    ├── base/                     the game as released
    │   ├── exefs/
    │   │   ├── main              the program: this is what starts
    │   │   ├── main.npdm         the program's details (title ID)
    │   │   ├── rtld, sdk, subsdk0 ...
    │   ├── romfs/                the game's data
    │   └── control.nacp          optional: name, title ID and age rating (artwork, Kid mode)
    └── updates/
        ├── 1.1.0/
        │   ├── exefs/main ...    an update, laid out like base/
        │   └── romfs/
        └── 1.2.0/ ...
```

- The **newest update** starts by default (the highest version folder under `updates/`). Set the game's **GAME
  VERSION** option to *Base game* to start `base/` instead.
- A folder without `base/` and `updates/` works too, with `exefs/` and `romfs/` straight inside it
  (`Game Name.sw2/exefs/main`).
- The emulators' own game lists don't show `.sw2` folders by themselves; start them from EmulationStation.

**Updates and DLC files** (`.nsp`, `.xci`, `.nsz`, `.xcz`) have a folder of their own, so they don't show up as games:

```
/userdata/updates_dlc/switch2-content/
├── info.txt      what goes where
├── updates/      game updates
└── dlc/          DLC
```

With **UPDATES AND DLC** on (the default), every emulator reads them from there without installing them, so one copy
works for all of them; leave the files in place. Files you kept in `/userdata/roms/switch2` for an earlier version
still work there, and **Switch 2 Manager > Settings > Updates and DLC > Move them** sorts them into the two folders.
Files in `/userdata/switch2-content`, the folder used at first, are moved over by the update.

Turn it off in EmulationStation (per game, or for the system) or in
Switch 2 Manager > Settings > Updates and DLC to use only what is installed in the emulator. Folders you added
yourself in the emulator's window are kept.

## In EmulationStation

**Choosing the emulator.** Eglantine and Lichii are EmulationStation emulators of their own, with their builds as
cores: Eglantine has Standard, PGO, PokeDinner, Orchid, Orchid PGO and Eden NX2; Lichii has Standard, PGO,
Fritchii and Hortensia PGO.

- **One game:** the game's *Advanced game options* > **EMULATOR**.
- **All games:** *Game settings > Per-system advanced configuration > Nintendo Switch 2* > **EMULATOR**, or
  **Switch 2 Manager > Settings > Default emulator** (the same setting).

A game's choice from an earlier version (its EMULATOR BUILD option) still counts until you pick an emulator for it.

**Options**, per game or for the whole system, in the same menus:

| Menu | Options |
|---|---|
| System | game version (newest update or base), updates and DLC from `switch2-content`, console mode, memory layout, language, region |
| Graphics | graphics API, resolution, VSync, upscaling filter, FSR sharpness, anti-aliasing, aspect ratio, frame generation (type and multiplier) |
| Advanced graphics | GPU and DMA accuracy, asynchronous shaders, disk shader cache, anisotropic filtering, ASTC decoding and recompression, VRAM usage, video decoding (NVDEC), frame pacing, extended dynamic state |
| CPU | CPU accuracy, multicore CPU emulation, speed limit |
| Game fixes | Mario Kart World frame rate (60 FPS with Lichii, dynamic 30-60, or 30), Hyrule Warriors: Age of Imprisonment frame rate, Ocarina of Time anti-aliasing (Lichii) |
| Controls | controller setup (automatic or the emulator's own), controller type (Pro Controller or Dual Joy-Cons), mouse as a USB mouse, Joy-Con 2 mouse (right or left Joy-Con, Lichii), the mouse button for both Joy-Cons as mice (Lichii) |
| Batocera's own | power mode, CPU cores (fast cores only), TDP, platform profile, video mode |

Options left on default use whatever is set in the emulator's own window. Every option is in both places: the
Switch 2 system's settings (all games) and each game's own (that game only, and it wins). Each emulator has its own
config folder, so ES settings go to the one the chosen build uses, once that emulator has started once and made it.

**Mouse controls.** Games made for the Joy-Con 2 mouse (Metroid Prime 4, Drag x Drive, and others): with Lichii, the
computer's mouse moves the Joy-Con 2 mouse whenever the game turns mouse controls on; choose the right or left
Joy-Con, and the button to hold for games that use both. **MOUSE AS A USB MOUSE** makes the mouse the console's USB
mouse, for games that take one, on every build.

**Starting games.** A game starts through Batocera's own launcher (batocera-launch, or emulatorlauncher on Batocera
43 and older) with a small plug-in in `launcher/`, the same way PS5 on Batocera does. So:

- **Hotkey + Start** ends the game, as for Batocera's own emulators.
- **Controllers** are set up automatically from Batocera's controller settings, player by player, as Pro
  Controllers (or Dual Joy-Cons). Batocera's hotkey becomes Home when it is a button of its own. To use a mapping
  made in the emulator's window instead, or motion controls, set **Controls > Controllers** to *Keep the emulator's
  own* (the automatic setup turns off SDL's HIDAPI drivers so the button numbers match Batocera's, which also turns
  off motion).
- **Two Joy-Cons as one controller**: pair both in EmulationStation, and while all their lights flash press **L** (or ZL) on
  the left one and **R** (or ZR) on the right one together. Batocera joins them, and the add-on uses the pair as one Dual
  Joy-Cons player and leaves out the two halves Batocera still lists. To use one Joy-Con alone, press its L and ZL (or
  R and ZR) together, or SL and SR. Motion needs the emulator's own setup (above), which handles Joy-Cons itself.
- **Switch 2 Pro Controller and GameCube controller, wireless (experimental)**: Batocera's Bluetooth menu can't pair these
  two, so Switch 2 Manager does: **Settings > Switch 2 controllers, wireless**, then hold the small Sync button until the
  lights move. They then work in Batocera's other games too. On the GameCube one L, R, ZL and Z are L, R, ZL and ZR in
  Switch 2 games, and C is Minus. The Pro Controller's C, GL and GR do nothing in games. One at a time, no rumble or
  motion, and it turns off after 15 minutes without a touch. **We haven't tried it with real controllers yet.** Other
  Bluetooth controllers might stutter while one is paired but not connected, and it is unknown whether this gets along
  with Lichii's Switch 2 Joy-Con direct; if there is trouble, turn one of them off.
  [Omakasera](https://github.com/rmach89/Omakasera) has this too, and both can be installed: a controller paired in one
  works in the other. Update both, because an Omakasera without the Pro Controller can keep it from connecting.
- Batocera's **power mode, TDP, CPU cores and video mode** options apply while the game runs.
- If a game doesn't start, EmulationStation shows why, with the log at `/userdata/system/logs/switch2-launch.log`.

If Batocera's launcher is missing or doesn't get to the game, the game starts directly, with the exit hotkey and
those options applied by the add-on itself. `BATOCERA_LAUNCHER=no` in `/userdata/system/add-ons/Switch2/switch2.conf`
always starts games directly.

**Saves** are kept in `/userdata/saves/switch2`, with Batocera's other saves: `eden/` for every build except Fritchii
(they share one save folder, so saves follow a game between emulators) and `fritchii/` for Fritchii. The emulators' own save folders become links
there, so games and the emulator windows find them as before. Saves already in an emulator are moved over the first
time; where both places had the same save, the one in `/userdata/saves` stays and the emulator's copy is kept beside
it in a `-kept-` folder. A save folder you linked elsewhere yourself is left as it is.

**The user profile is shared too** (`eden-profile/`). Saves belong to a user, and each emulator makes a user of its own,
so without this one emulator doesn't find another's saves, and Eden NX2 warns about "save directories with no attached
profile". The first time, saves split between emulators are brought together under the user with the newest save. Where
two had a save for the same game, the newest is used and the older one is kept with a user called "Older saves". The
saves as they were are copied to `eden-backup-<date>/` first; delete that folder once you've checked your games. An
emulator with several users keeps them apart.

<a id="theme-artwork"></a>**Theme artwork.** Every installed theme gets Switch 2 artwork in its own style, as PS5 on Batocera does for
PS5. Wherever a theme has art for the Switch, or failing that for another Nintendo console every theme has (Wii U,
Wii, GameCube, N64), the add-on draws the Switch 2 version in the same size and format: logos (light or dark to
match), consoles, controllers, backgrounds, and whole per-system folders with their layout files. On top of that, the
boot service puts the Switch 2 logo and background into theme folders named `logos` and `background`. This runs at
every boot in the background, so a theme you add is covered after the next restart, or straight away with **Switch 2
Manager > Add Switch 2 artwork to my themes**. The pictures are kept in `/userdata/system/add-ons/Switch2/theme-art`
and linked into the themes; uninstalling takes them away again.

**Kid mode.** Getting artwork also marks each game for EmulationStation's Kid mode from its own age rating
(10 or younger), unless you've set it yourself.

## Updating

**Switch 2 Manager > Update everything** updates everything in one go, right in the window: first the add-on itself
from this repo, then every emulator build you have installed. The progress bar shows each step and download with a
percentage. It shows a summary when it's done, including any build that had no download for this computer, and keeps
a log at `/userdata/system/add-ons/Switch2/update.log`. With no emulators installed yet, it downloads them all.

<img src="docs/images/update.png" alt="Update everything" width="620">

**New emulators.** When the add-on gains an emulator you don't have, the next Update everything lists it before
anything downloads: *Download them*, or *Not now* (the rest is updated, and the next update asks again). Once you
have it, a build you delete isn't downloaded again.

<img src="docs/images/new-emulators.png" alt="New emulators" width="560">


- No token is needed while this repo is public. If it's private, it asks for your read-only GitHub token and can remember it on that Batocera (stored readable only by root in the add-on folder, deleted on uninstall). Leave it empty to update only the emulators.
- If a remembered token stops working (expired or deleted), it offers to forget it so you're asked for a new one.
- Add-on updates need an install done with the curl command; a zip install can still update its emulators.

To update only the emulators from a terminal:

```bash
python3 /userdata/system/add-ons/Switch2/Switch2-Updater.py --check
python3 /userdata/system/add-ons/Switch2/Switch2-Updater.py --update
```

Each build updates on its own, so one failing doesn't block the others. Downloads are checked (size, file type, and SHA-256 when GitHub publishes it) before anything is replaced, and the previous build is kept in `update-backups/`.

**Stable or nightly.** Each emulator can follow its newest builds (nightly, the default, daily builds included) or only
its releases (stable, such as Eglantine v0.1.0 or Lichii's versioned releases). Choose in **Switch 2 Manager >
Settings > Emulator builds**; the next Update everything switches to them. While an emulator has no stable Linux
release yet (Fritchii publishes only pre-releases), stable takes its newest build.

Settings live in `/userdata/system/add-ons/Switch2/updater.conf`:

```ini
channel=nightly       # or stable; channel_eglantine=, channel_lichii=... for one emulator
lichii_tag=latest     # or pin a release, e.g. build-228
auto_update=0         # 1 = check the launched build once a day at game start
```

(**Switch 2 Manager > Settings > Emulator updates when a game starts** changes `auto_update` for you.)

## Uninstall

**Switch 2 Manager > Uninstall Switch 2**, or:

```bash
curl -fsSL https://raw.githubusercontent.com/rmach89/Switch-2-for-Batocera/main/uninstall.sh | bash
```

It asks before deleting the downloaded emulators and your Switch 2 options. It never touches your games, keys, firmware, saves (`/userdata/saves/switch2`), updates and DLC (`/userdata/updates_dlc/switch2-content`), artwork or emulator settings.

## Troubleshooting

- **Switch 2 Manager > Check this computer** checks glibc, GPU and Vulkan, RAM, Batocera's launcher, installed builds, keys, firmware, saves, game folders, shortcuts and the boot service.
- If a game doesn't start, EmulationStation shows why. The last launch is logged to `/userdata/system/logs/switch2-launch.log` (**Switch 2 Manager > Show the last game log**).
- A problem with the add-on itself: **Switch 2 Manager > Send a log to the developer**. Problems inside a game go to the emulator's own GitHub page.
- After installing or updating, restart EmulationStation if the Switch 2 system or its options look out of date.
- After an emulator update, clear the game's shader cache if you see glitches: **Switch 2 Manager > Clear shader cache**.
- **An emulator window doesn't respond** (no clicks, Alt+F4 does nothing): it is waiting on a question window that
  opened behind it. Press **Alt+Tab** to bring the question forward. The add-on answers the first-start import
  question itself, so this should be rare; if it happens, the launch log says which emulator it was.

## Known limits

- Switch 2 Manager, the F1 menus and updating are in use on a real Batocera PC. Starting games through Batocera's
  launcher plug-in (built the same way as PS5 on Batocera's) and the automatic controller mapping follow Batocera's
  own code but haven't been confirmed on many machines yet.
- Folder names were read from each emulator's source: Eglantine `eglantine`, Lichii `lichii`, Eden NX2 `eden-nx2`,
  Hortensia `hortensia`, Orchid `orchid` (or `eden` if you had it). Fritchii's (`fritchii`) and PokeDinner's
  (tried as `pokedinner`, then `eglantine`, then `eden`) couldn't be read from their source; the launch log names the
  folder used (`Emulator folder:`), which is the thing to check if ES settings don't reach one of them.
- Hortensia's last source change was 18 November 2026, so most of it is an older Lichii; current Lichii is the better
  choice unless you need what only Hortensia has (frameskip, the Pokémon Pokopia photo fix). It publishes no
  standard Linux build, only PGO.
- The automatic controller setup is written from Batocera's button numbers and hasn't been tried on every controller yet; if a button is wrong, set **Controllers** to *Keep the emulator's own* and map it in the emulator's window.
- Theme artwork follows each theme's own Switch (or Wii U, Wii, GameCube, N64) pictures; a theme with none of those gets only the logo and background placed by folder name.
- The game fixes and the Joy-Con 2, Joy-Con 2 mouse and microphone settings are Lichii's (the frame-rate modes other than 60 FPS also work in Eglantine); other builds ignore them.
- Made for Batocera. Hippos Linux (built on Batocera's EmulationStation) isn't supported yet.

## Command line

Everything the windows do can also be run in Batocera's terminal (F1 > Applications > xterm, or SSH):

```sh
A=/userdata/system/add-ons/Switch2
python3 $A/switch2.py scrape [game ...]        # artwork for the games named, or for every game without any
python3 $A/switch2.py games                    # list the games with the title IDs found in them
python3 $A/switch2.py unscraped                # how many games have no artwork yet
python3 $A/switch2.py link-saves               # move saves to /userdata/saves/switch2 and link them
python3 $A/switch2.py theme-art [--remove]     # add Switch 2 artwork to every theme (or take it away)
python3 $A/switch2.py clear-shaders [ID ...] [--driver]   # delete shader caches (of these title IDs; all if none)
python3 $A/switch2.py data-folder lichii_pgo   # the folder a build keeps its keys and settings in
python3 $A/switch2.py es-apps [--remove]       # make the Switch 2 Apps folder again (or take it away)
python3 $A/switch2-launch.py stop              # end the running game (what Hotkey + Start does)
bash    $A/Update-Switch2.sh                   # update the add-on and the emulators (asks in the terminal)
bash    $A/Eglantine-Compatibility-Check.sh    # the computer check
python3 $A/Switch2-Updater.py --check          # which emulator builds have updates
```

`install.sh` installs everything with no questions. Options go after `bash -s --`: `--only pgo,lichii_pgo` installs
only those builds, `--no-download` installs only the scripts, `--update` updates the add-on and keeps settings and
emulators, `--check` exits 10 when a newer add-on version is out, and `--menu` opens the old text setup menu
instead.

## Settings files

Switch 2 Manager writes these for you; they are plain text if you want to look.

| File in `/userdata/system/add-ons/Switch2/` | What's in it |
|---|---|
| `updater.conf` | emulator builds: `channel` (stable or nightly, also per emulator), `lichii_tag`, `auto_update`, the release pages to use |
| `scraper.conf` | artwork sites and their order, your logins for them, combined picture style, which pictures to keep |
| `switch2.conf` | `WINDOW_THEME` (system, dark, light); `es_apps_hidden` (entries left out of the Switch 2 Apps folder); `BATOCERA_LAUNCHER=no` to start games without Batocera's launcher; `SDL_...` or `QT_...` lines are passed to the emulator; `ARTWORK_RELAY` and `LOG_RELAY` to use another relay |
| `selected-emulator` | the default build when EmulationStation has none set |

Game and system options chosen in EmulationStation live in Batocera's own `/userdata/system/batocera.conf`
(`switch2.emulator`, `switch2.core`, `switch2["Game.sw2"].eglantine_resolution=...`).

## The relay and the artwork collection

The add-on's own artwork and the send-log button both go through one small Cloudflare Worker, the relay that
[PS5 on Batocera](https://github.com/rmach89/ps5bato) also uses (`relay/worker.js` there). It holds the GitHub token,
so nobody using the add-on needs a login, and nothing secret is in this repo.

- **Artwork**: the relay reads the private repo `rmach89/switch2artwork` and serves it at `/switch2/artwork/`, only to
  requests from the add-on. Changes there reach everyone within about ten minutes.
- **Logs**: logs sent from Switch 2 Manager become issues on this repo, at most 5 a day per computer.
- **IGDB, TheGamesDB and RAWG**: the relay asks them with the add-on's keys, so nobody needs their own. A key
  someone enters in Switch 2 Manager goes to the site directly instead. Answers are cached for a week, which saves
  the keys' allowances.
- **ScreenScraper**: the relay asks ScreenScraper with the add-on's developer login, so nobody needs one of their
  own. ScreenScraper puts that login in every picture address, so the relay rewrites those to come through it too,
  and the login never reaches anyone's computer. Pictures and searches are cached, so the same game asked by many
  people uses the developer login once. Someone who enters their own developer login asks ScreenScraper directly.

**Adding artwork** to the collection: one folder per game, named after its title (`Mario Kart World`) or its
16-digit title ID (`0100F4C01A1E6000`), holding any of `box.png`, `boxback.jpg`, `box3d.png`, `logo.png`,
`fanart.jpg`, `screenshot.jpg` (more as `screenshot-2.jpg`), `titleshot.png`, `disc.png` (the game card) and
`video.mp4`. PNG, JPG and WebP all work. The collection's own README has the details.

**Setting up the relay** (maintainer): deploy `relay/worker.js` from PS5 on Batocera as a Cloudflare Worker with a
fine-grained GitHub token (secret `GITHUB_TOKEN`) that has **Issues: Read and write** on this repo and
**Contents: Read-only** on `switch2artwork`, and optionally a KV namespace bound as `LIMITS` for the daily log limit. `SWITCH2_REPOSITORY` and
`SWITCH2_ARTWORK_REPOSITORY` change where Switch 2 logs and artwork come from. For IGDB, TheGamesDB and RAWG, add the secrets `IGDB_ID` and
`IGDB_SECRET` (a Twitch client ID and secret), `TGDB_KEY` and `RAWG_KEY`; PS5 on Batocera uses the same ones.
For ScreenScraper, add the secrets
`SS_DEVID` and `SS_DEVPASSWORD` (your ScreenScraper developer login); `SS_SOFTNAME` sets the software name sent with
it. After changing the worker, redeploy it.

## Files

```
install.sh                                  one-command installer (curl ... | bash)
Install-Eglantine-GUI.sh                    old text setup menu (only with install.sh --menu)
Install-Eglantine-Batocera-Compatibility.sh installer
system/add-ons/Switch2/                     launcher, updater, settings helper, checker,
                                            F1 shortcut scripts, uninstaller, icons,
                                            Switch 2 Manager (switch2-manager, switch2.py,
                                            scraper.py, mix.py, pad.py) and mix/ templates,
                                            game start (switch2-launch.py, Launch.sh,
                                            switch2-pads.py, power.py), launcher/ plug-ins,
                                            theme artwork (switch2_themes.py, assets/theme/),
                                            Switch 2 Apps cases and logos (assets/apps/)
system/configs/emulationstation/            Switch 2 system and per-game options
system/services/switch2                     boot service (symlinks only)
```

## Credits and legal

- The emulators are the work of their own developers: [Eglantine](https://github.com/Eglantine-Community/Eglantine),
  [Lichii](https://github.com/zortos293/Lichii), Orchid (by MythosOfs; [the copy the add-on uses](https://github.com/ishtiaq156/Orchid)),
  [Fritchii](https://github.com/Frizti/Fritchii), [Eden NX2](https://github.com/eden-nx2/eden-nx2),
  [Hortensia](https://github.com/justr4mzi/hortensia) and PokeDinner, all descended from Eden. This add-on only
  downloads their official releases and starts them; it contains no emulator code. The build lists show each
  emulator's own icon, taken from the copy you installed.
- Switch 2 Manager's artwork scraper, windows, theme artwork and Batocera launcher plug-in are ported from
  [PS5 on Batocera](https://github.com/rmach89/ps5bato). Artwork details from RAWG: [rawg.io](https://rawg.io).
- The Switch 2 background is the one from [Carbon](https://github.com/fabricecaruso/es-theme-carbon), Batocera's own theme.
- The wireless Switch 2 controller support is Omakasera's `switch2gc.py`, which learned from Linux's own driver,
  ndeadly's switch2_controller_research and trevlars' switch2-controllers-linux (MIT, see
  [helpers-licenses.txt](system/add-ons/Switch2/helpers-licenses.txt)).
- Licensed under the GNU General Public License, version 2 or later (GPL-2.0-or-later), the same as PS5 on
  Batocera: see [LICENSE](LICENSE). The combined picture templates are by rmach89.
- Not affiliated with or endorsed by Nintendo. Nintendo Switch 2 is a trademark of Nintendo. No games, keys or
  firmware are included or linked; use only what you dumped from a console you own.
