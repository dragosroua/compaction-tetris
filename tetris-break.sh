#!/bin/bash
# tetris-break.sh — pop the Tetris break in a NEW terminal window.
# Used by both the interval daemon and the Claude Code PreCompact hook
# (hooks are non-interactive, so the game must open its own window).
#
# Usage: tetris-break.sh [minutes]   (default: 5-minute soft break timer)

MINUTES="${1:-5}"
GAME="$(cd "$(dirname "$0")" && pwd)/tetris.py"
CMD="python3 '$GAME' --minutes $MINUTES"

# Don't stack windows if a break is already running
pgrep -f "tetris.py" >/dev/null && exit 0

if [ -d "/Applications/iTerm.app" ]; then
  osascript <<EOF
tell application "iTerm"
  create window with default profile command "/bin/bash -c \"$CMD\""
  activate
end tell
EOF
else
  osascript <<EOF
tell application "Terminal"
  do script "$CMD; exit"
  activate
end tell
EOF
fi
