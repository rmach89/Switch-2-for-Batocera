# The Switch 2 add-on as an emulator for emulatorlauncher (Batocera 43 and older).
# SPDX-License-Identifier: GPL-2.0-or-later
import os

from ... import Command
from ..Generator import Generator


class Switch2Generator(Generator):

    def getHotkeysContext(self):
        return {"name": "switch2", "keys": {"exit": os.environ["SWITCH2_STOP"]}}

    def generate(self, system, rom, playersControllers, *_):
        environment = {}
        try:
            from configgen.controller import generate_sdl_game_controller_config
            environment["SDL_GAMECONTROLLERCONFIG"] = generate_sdl_game_controller_config(playersControllers)
        except Exception:
            # this version has another function for it; the emulator then uses its own mappings
            pass
        return Command.Command(array=["python3", os.environ["SWITCH2_SCRIPT"], "run"], env=environment)

    def supportsInternalBezels(self):
        # Switch 2 games fill the screen
        return True

    def getInGameRatio(self, *_):
        return 16 / 9
