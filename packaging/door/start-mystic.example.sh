#!/bin/sh
# Configure these two private/local paths before installing the menu entry.
set -eu
BBS_ROOT=/opt/mystic
CONFIG=/etc/eternal-link/board.json
case "${1-}" in ''|*[!0-9]*) echo 'A numeric Mystic node number is required.' >&2; exit 2 ;; esac
PACKAGE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec /usr/bin/python3 "$PACKAGE/door/door.py" --config "$CONFIG" --door-sys "$BBS_ROOT/temp$1/DOOR.SYS"
