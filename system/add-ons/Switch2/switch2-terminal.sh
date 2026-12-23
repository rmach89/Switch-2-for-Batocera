#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Opens a terminal window running a Switch 2 script. Used by the F1 menu
# shortcuts.  Usage: switch2-terminal.sh <script> [args...]
TITLE="Switch 2 Setup"
for t in xterm lxterminal xfce4-terminal; do
    if command -v "$t" >/dev/null 2>&1; then
        case "$t" in
            xterm) exec xterm -T "$TITLE" -fa Monospace -fs 13 -geometry 110x32 -e bash "$@" ;;
            *)     exec "$t" -T "$TITLE" -e "bash $(printf '%q ' "$@")" ;;
        esac
    fi
done
# No terminal program: run directly (works when started from a terminal).
exec bash "$@"
