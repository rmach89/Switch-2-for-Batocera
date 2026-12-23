# The Switch 2 add-on as an emulator for batocera-launch (Batocera 44 and newer).
# SPDX-License-Identifier: GPL-2.0-or-later
from __future__ import annotations

import os

from batocera_common.dataclasses import cached_dataclass, cached_property
from batocera_launch import Command, Emulator


@cached_dataclass
class Switch2(Emulator):
    needs_sdl_game_controller_config = True

    @cached_property
    def hotkeygen_context(self):
        return {"name": "switch2", "keys": {"exit": os.environ["SWITCH2_STOP"]}}

    @property
    def handles_bezels(self):
        # Switch 2 games fill the screen
        return True

    @cached_property
    def in_game_ratio(self):
        return 16 / 9

    async def configure(self):
        return Command(["python3", os.environ["SWITCH2_SCRIPT"], "run"])
