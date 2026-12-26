Nintendo Switch 2 for Batocera: Eglantine + Lichii
==================================================

Adds a "Nintendo Switch 2" system to EmulationStation with ten emulator
builds you can pick per game: Eglantine Standard, Eglantine PGO, Eglantine
PokeDinner, Lichii Standard, Lichii PGO, Orchid, Orchid PGO, Fritchii, Eden
NX2 and Hortensia PGO. When the add-on gains a new emulator,
Update everything says so and asks before downloading it. Each emulator keeps its own folder for keys and firmware
(~/.local/share/eglantine, lichii, orchid, fritchii, eden-nx2, hortensia),
so install your keys and firmware in each one you use. Lichii and Eglantine
used Eden's folder before: on the first start of Eglantine, Lichii,
Hortensia or Eden NX2 the add-on copies your Eden data to the emulator's own
folder (from F1 it asks first). If an emulator window ever stops responding,
press Alt+Tab: a question window is hiding behind it.

REQUIREMENTS
- Batocera on x86_64 or aarch64, with glibc 2.39 or newer. Both Eglantine
  and Lichii publish AppImages that need glibc 2.39+. The installer and the
  verification check tell you if your Batocera is too old; nothing in the
  system is ever changed to work around it.
- A Vulkan GPU; 16 GB RAM recommended.
- Your own game dumps, keys and firmware (NOT included).

INSTALL
1. Copy this ZIP to Batocera and extract it into its OWN folder, for example
   /userdata/Switch-2-for-Batocera-main (that is the folder GitHub's
   "Download ZIP" creates; do not extract it directly into /userdata).
2. From the Batocera terminal (or F1 file manager > Applications > xterm):
     bash /userdata/Switch-2-for-Batocera-main/Install-Eglantine-Batocera-Compatibility.sh
   It installs the add-on with all ten builds (add --only pgo,lichii_pgo for
   just Eglantine PGO and Lichii PGO). Downloads show live progress.
3. Open F1 > Applications > Eglantine (or Lichii) to install your keys and
   firmware. Controllers need no setup: the ones configured in Batocera are used.
4. Everything else is in F1 > Applications > Switch 2 Manager, also found in
   the Switch 2 Apps folder at the top of EmulationStation's Switch 2 list.
5. Restart EmulationStation (Main menu > Quit > Restart EmulationStation).

Games start through Batocera's own emulator launcher, so HOTKEY+START exits
a game, controllers are set up automatically, and Batocera's power, TDP, CPU
and video mode options apply. If a game doesn't start, EmulationStation
shows why.

After installing, the F1 file manager has four shortcuts under Applications:
  Eglantine           asks Standard / PGO / PokeDinner / Orchid / Orchid PGO / Eden NX2
  Lichii              asks Standard / PGO / Fritchii / Hortensia PGO
  Switch 2 Manager    artwork, updates, computer check, logs, settings
  Switch 2 Uninstall  removes the add-on
Only builds you have downloaded are offered; with one installed it opens
straight away. Icons: Eglantine = flower, Lichii = litchi fruit,
Manager = Switch 2 icon with a gear, Uninstall = Switch 2 icon
(assets/icon-*.png). Use the Eglantine and Lichii shortcuts to install keys
and firmware.
Batocera rebuilds /usr/share at every boot, so a small service named
"switch2" (/userdata/system/services/switch2) symlinks the shortcuts and the
Switch 2 logo (into every installed theme) back into place at startup. It only creates links to files in
/userdata; nothing is copied into the system and no overlay is saved.
The installer tries to switch it on; if the shortcuts or logo are missing
after a reboot, turn on "switch2" in Main menu > System settings > Services.
You don't need to keep the extracted folder: Switch 2 Manager updates the
add-on and the emulators.

UNINSTALL
F1 > Applications > Switch 2 Uninstall, or:
  bash /userdata/system/add-ons/Switch2/Uninstall-Switch2.sh
It asks whether to delete the downloaded emulators and your Switch 2 options.
It never deletes your games, keys, firmware, saves (/userdata/saves/switch2),
artwork or emulator settings.

Non-interactive install:
  bash Install-Eglantine-Batocera-Compatibility.sh [--no-download] [--only pgo,lichii_pgo]

GAMES
Put games in /userdata/roms/switch2/ as a .nsp, .xci or .nup file, or as a
folder ending in .sw2 holding the extracted game:

  Mario Kart World.sw2/
    base/
      exefs/main          the program that starts (plus main.npdm, sdk...)
      romfs/              the game's data
      control.nacp        optional: name, title ID, age rating
    updates/
      1.1.0/exefs/main    each update laid out like base/
      1.1.0/romfs/

The newest update starts by default; set GAME VERSION to "Base game" in the
game's options to start base/ instead. A folder with exefs/ and romfs/
straight inside it (Game.sw2/exefs/main) works too.

Update and DLC files (.nsp, .nsz, .xci, .xcz) have their own folders:
  /userdata/switch2-content/updates
  /userdata/switch2-content/dlc
Every emulator reads them from there without installing them, so leave them in
place. To use only what is installed in the emulator, set UPDATES AND DLC to
"Installed only" in EmulationStation, or turn it off in Switch 2 Manager >
Settings > Updates and DLC.

THEME ARTWORK
Every theme gets Switch 2 artwork drawn in its own style wherever it has art
for the Switch (or Wii U, Wii, GameCube, N64), at every boot. After adding a
theme: Switch 2 Manager > Add Switch 2 artwork to my themes.

CHOOSING A BUILD AND SETTINGS
- Per game: open the game's options menu in the game list > Advanced game
  options > EMULATOR (Eglantine or Lichii, and the build), plus graphics,
  CPU, controller and Batocera power/video options.
- For all games: Main menu > Game settings > Per-system advanced
  configuration > Nintendo Switch 2 > EMULATOR, or Switch 2 Manager >
  Settings > Default emulator (the same setting).
- CONTROLS > CONTROLLERS: "Automatic" uses the controllers set up in
  Batocera; "Keep the emulator's own" uses a mapping made in the emulator's
  window (needed for motion controls).
- CONTROLS > mouse: the mouse as the console's USB mouse, and (Lichii) which
  Joy-Con 2 it is in mouse-controlled games such as Metroid Prime 4.
Options you leave on default use whatever is set in the emulator's own window.
Every option is both in the system's settings (all games) and in each game's.

SHADER CACHE
If a game shows glitches or stutters badly after an emulator update:
Switch 2 Manager > Clear shader cache, and pick the game.

SAVES
Saves are kept in /userdata/saves/switch2: eden/ for every build except
Fritchii (they share one save folder), fritchii/ for Fritchii.
The emulators' own save folders are links there. Saves already in an
emulator are moved over the first time; nothing is deleted.

ARTWORK
Batocera's scraper has no Switch 2 system, so use Switch 2 Manager > Get
artwork and details for my games. It asks the add-on's own artwork
collection first (no login), then ScreenScraper, LaunchBox, IGDB and other
sites (logins in Switch 2 Manager > Settings > Artwork sites and logins).
The game's picture can be a combined picture from a template (Nintendo
Switch 2, or Nintendo Switch 2 Zelda 40th Anniversary); add your own
templates in /userdata/system/add-ons/Switch2/mix/.

UPDATING
Switch 2 Manager > Update everything updates the add-on and every installed
emulator, right in the window. (Add-on updates need an install done with
the curl command from the README.) To update only the emulators: setup
menu > "Update emulators", or:
  python3 /userdata/system/add-ons/Switch2/Switch2-Updater.py --check
  python3 /userdata/system/add-ons/Switch2/Switch2-Updater.py --update
Each build updates on its own; one failing does not block the others.
Downloads are checked (size, file type, and SHA-256 when GitHub publishes
it) before replacing anything; the previous build is kept in update-backups/.
Settings live in /userdata/system/add-ons/Switch2/updater.conf:
  lichii_tag=latest      (or pin, e.g. build-228)
  auto_update=0          (1 = check the launched build once a day at game start)
The old Eglantine-Updater.py and Lichii-Updater.py commands still work.

TROUBLESHOOTING
- Switch 2 Manager > Check this computer checks glibc, GPU/Vulkan, RAM, Batocera's launcher, builds,
  keys, firmware, saves and your game folders.
- Switch 2 Manager > Show the last game log, or read
  /userdata/system/logs/switch2-launch.log
- Problems with the add-on itself: Switch 2 Manager > Send a log to the
  developer. Problems inside a game go to the emulator's own GitHub page.
- After an emulator update, clear the game's shader cache if you see glitches.

THEME LOGO AND BACKGROUND
At every boot the "switch2" service links assets/switch2.png (logo) and
assets/switch2-background.jpg (background) into every installed theme:
Batocera's own themes and any in /userdata/themes. Logos go into folders
named "logos" or "logo" (including variants such as "logos-white"),
backgrounds into folders named "background" or "backgrounds". These are
symlinks, not copies, and no overlay is used.
If a theme has its own Switch 2 logo or background (Carbon does), the
add-on's is shown instead. Built-in themes get theirs back from the system
at the next boot after uninstalling; in /userdata/themes the original is
kept as <name>.switch2-orig and restored on uninstall.
New theme installed? Restart, or run: bash /userdata/system/services/switch2 start

TESTING NOTE
These scripts were tested in a simulated Batocera folder layout, not on real
Batocera hardware, and the emulators are very early, experimental software.
