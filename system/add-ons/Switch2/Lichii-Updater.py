#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compatibility wrapper: Lichii Standard/PGO via Switch2-Updater.py.

  (no args)       install Lichii builds that are missing
  --update        update to the configured tag (updater.conf lichii_tag)
  --force         re-download
"""
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
if "--update" not in args and "--check" not in args:
    args.append("--install-missing")
args += ["--only", "lichii_standard,lichii_pgo"]
os.execv(sys.executable, [sys.executable, os.path.join(here, "Switch2-Updater.py")] + args)
