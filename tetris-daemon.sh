#!/bin/bash
# tetris-daemon.sh — pops a Tetris break at random intervals centered on 30 min.
# Interval is uniform in [BASE - JITTER, BASE + JITTER] so it feels random,
# not metronomic.
#
#   start:  nohup ./tetris-daemon.sh >/dev/null 2>&1 &
#   stop:   pkill -f tetris-daemon.sh
#
# Or install the launchd agent (see com.dragosroua.tetrisbreak.plist) so it
# survives reboots.

BASE=1800      # 30 min
JITTER=600     # ± 10 min
BREAK_MIN=5    # soft break length passed to the game
QUIET_START=22 # no pop-ups from 22:00...
QUIET_END=8    # ...to 08:00

DIR="$(cd "$(dirname "$0")" && pwd)"

while true; do
  SLEEP=$(( BASE - JITTER + RANDOM % (2 * JITTER) ))
  sleep "$SLEEP"

  HOUR=$(date +%H | sed 's/^0//')
  if [ "$HOUR" -ge "$QUIET_START" ] || [ "$HOUR" -lt "$QUIET_END" ]; then
    continue
  fi

  # Skip if the screen is locked (no point popping a window).
  # Exits 1 only when we can positively confirm the lock; if pyobjc isn't
  # installed the check is skipped and the break fires normally.
  if ! python3 -c "
import sys
try:
    import Quartz
    d = Quartz.CGSessionCopyCurrentDictionary()
    sys.exit(1 if d and d.get('CGSSessionScreenIsLocked', 0) else 0)
except ImportError:
    sys.exit(0)
" 2>/dev/null; then
    continue
  fi

  "$DIR/tetris-break.sh" "$BREAK_MIN"
done
