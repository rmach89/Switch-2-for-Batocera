#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Switch 2 for Batocera - one-line uninstaller.
#
#   curl -fsSL https://raw.githubusercontent.com/rmach89/Switch-2-for-Batocera/main/uninstall.sh | bash
#
# Runs the installed add-on's own uninstaller, which asks before deleting the
# emulators or your Switch 2 options. Options go after "bash -s --":
#   --yes (or --ignore-warning)   no questions
#   --keep-emulators              keep the downloaded emulators
#   --remove-settings             also remove your Switch 2 options
UNINSTALLER="${USERDATA:-/userdata}/system/add-ons/Switch2/Uninstall-Switch2.sh"
if [[ ! -f "$UNINSTALLER" ]]; then
    echo "Switch 2 for Batocera is not installed."
    exit 0
fi
bash "$UNINSTALLER" "$@"
exit $?
