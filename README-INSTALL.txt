Nintendo Switch 2 emulation for Batocera — Eglantine + Lichii
==============================================================

Adds a "Nintendo Switch 2" system to EmulationStation with eight emulator
builds you can pick per game: Eglantine Standard, Eglantine PGO, Eglantine
PokeDinner, Lichii Standard, Lichii PGO, Orchid, Orchid PGO and Fritchii.
Fritchii keeps its own data folder (~/.local/share/fritchii), so install your
keys and firmware in it too (F1 > Lichii > Fritchii).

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
     bash /userdata/Switch-2-for-Batocera-main/Install-Eglantine-GUI.sh
3. Choose "Install / repair". Downloads show live progress.
4. Choose "Open emulator window" to install your keys and firmware and to map
   your controller. Set an "exit game" hotkey there too, because this system
   is launched with its own script rather than Batocera's emulator launcher,
   so Batocera's HOTKEY+START exit is not guaranteed to work.
5. Restart EmulationStation (Main menu > Quit > Restart EmulationStation).

After installing, the F1 file manager has three shortcuts under Applications:
  Eglantine           asks Standard / PGO / PokeDinner / Orchid / Orchid PGO
  Lichii              asks Standard / PGO / Fritchii
  Switch 2 Uninstall  removes the add-on
Only builds you have downloaded are offered; with one installed it opens
straight away. Icons: Eglantine = flower, Lichii = litchi fruit,
Uninstall = Switch 2 icon (assets/icon-*.png). Use the Eglantine and Lichii
shortcuts to install keys and firmware and to map controllers.
Batocera rebuilds /usr/share at every boot, so a small service named
"switch2" (/userdata/system/services/switch2) symlinks the shortcuts and the
Switch 2 logo (into every installed theme) back into place at startup. It only creates links to files in
/userdata; nothing is copied into the system and no overlay is saved.
The installer tries to switch it on; if the shortcuts or logo are missing
after a reboot, turn on "switch2" in Main menu > System settings > Services.
Keep the extracted folder if you want the setup menu later (updates, default
build, verification); otherwise extract the ZIP again when you need it.

UNINSTALL
F1 > Applications > Switch 2 Uninstall, or the setup menu's "Uninstall", or:
  bash /userdata/system/add-ons/Switch2/Uninstall-Switch2.sh
It asks whether to delete the downloaded emulators and your Switch 2 options.
It never deletes your games, keys, firmware, saves or emulator settings.

Non-interactive install:
  bash Install-Eglantine-Batocera-Compatibility.sh [--no-download] [--only pgo,lichii_pgo]

GAMES
Put games in /userdata/roms/switch2/ as either
- a folder named "Game Name.sw2" holding the extracted game
  (base/exefs/main and optionally updates/<version>/exefs/main), or
- a .nsp, .xci or .nup file.
For .sw2 folders the newest update is launched; set GAME VERSION to
"Base game" in the game's options to launch the base instead.

CHOOSING A BUILD AND SETTINGS
- Per game: open the game's options menu in the game list > Advanced game
  options > EMULATOR (Eglantine or Lichii, and the build), plus graphics,
  CPU, controller and Batocera power/video options.
- For all games: Main menu > Game settings > Per-system advanced
  configuration > Nintendo Switch 2, or the setup menu's
  "Choose default emulator build".
Options you leave on default use whatever is set in the emulator's own window.
Eglantine, Lichii and Orchid share the same config folder, so settings carry
over between them. Fritchii keeps its own.

UPDATING
Setup menu > "Update emulators", or:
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
- Setup menu > "Run verification" checks glibc, GPU/Vulkan, RAM, builds,
  keys, firmware and your game folders.
- Setup menu > "View last game launch log", or read
  /userdata/system/logs/switch2-launch.log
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
