#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compatibility wrapper: Eglantine Standard/PGO/PokeDinner via Switch2-Updater.py.

  (no args)           update the three Eglantine builds
  --install-missing   download only the ones that are absent
"""
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
if "--install-missing" not in args and "--check" not in args and "--update" not in args:
    args.append("--update")
args += ["--only", "standard,pgo,pokedinner"]
os.execv(sys.executable, [sys.executable, os.path.join(here, "Switch2-Updater.py")] + args)
