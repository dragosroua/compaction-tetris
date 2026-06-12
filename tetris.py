#!/usr/bin/env python3
"""
tetris.py — a tiny zen Tetris break for the terminal.

Zero dependencies (stdlib curses only). Designed to pop up as a short
relaxation break: quit any time with `q`, pause with `p`.

Controls:
  ← →   move        ↑ / x  rotate CW      z  rotate CCW
  ↓     soft drop   space  hard drop      p  pause      q  quit
"""

import curses
import random
import time
import sys

BOARD_W, BOARD_H = 10, 20
TICK_BASE = 0.65          # seconds per gravity step at level 1
LEVEL_LINES = 10          # lines per level
BREAK_SECONDS = 0         # optional soft time limit (0 = none), see --minutes

# Tetromino definitions: list of rotation states, each a list of (x, y) cells
SHAPES = {
    "I": [[(0, 1), (1, 1), (2, 1), (3, 1)], [(2, 0), (2, 1), (2, 2), (2, 3)]],
    "O": [[(1, 0), (2, 0), (1, 1), (2, 1)]],
    "T": [[(0, 1), (1, 1), (2, 1), (1, 0)], [(1, 0), (1, 1), (1, 2), (2, 1)],
          [(0, 1), (1, 1), (2, 1), (1, 2)], [(1, 0), (1, 1), (1, 2), (0, 1)]],
    "S": [[(1, 0), (2, 0), (0, 1), (1, 1)], [(1, 0), (1, 1), (2, 1), (2, 2)]],
    "Z": [[(0, 0), (1, 0), (1, 1), (2, 1)], [(2, 0), (1, 1), (2, 1), (1, 2)]],
    "J": [[(0, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (2, 0), (1, 1), (1, 2)],
          [(0, 1), (1, 1), (2, 1), (2, 2)], [(1, 0), (1, 1), (0, 2), (1, 2)]],
    "L": [[(2, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (1, 1), (1, 2), (2, 2)],
          [(0, 1), (1, 1), (2, 1), (0, 2)], [(0, 0), (1, 0), (1, 1), (1, 2)]],
}
COLORS = {"I": 6, "O": 3, "T": 5, "S": 2, "Z": 1, "J": 4, "L": 7}
SCORES = {1: 100, 2: 300, 3: 500, 4: 800}  # lines cleared -> points x level

ZEN = [
    "breathe in, drop the piece, breathe out",
    "the line clears itself when the time is right",
    "assess the next piece, decide, then do",
    "no block is wasted, only misplaced",
    "stack lightly — you can always start again",
]


# ----------------------------- core logic (testable) -----------------------

class Game:
    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.board = [[None] * BOARD_W for _ in range(BOARD_H)]
        self.bag = []
        self.score = 0
        self.lines = 0
        self.level = 1
        self.over = False
        self.cur = self._next_piece()
        self.nxt = self._next_piece()

    def _next_piece(self):
        if not self.bag:
            self.bag = list(SHAPES.keys())
            self.rng.shuffle(self.bag)
        kind = self.bag.pop()
        return {"kind": kind, "rot": 0, "x": BOARD_W // 2 - 2, "y": 0}

    def cells(self, piece=None):
        p = piece or self.cur
        return [(p["x"] + cx, p["y"] + cy)
                for cx, cy in SHAPES[p["kind"]][p["rot"] % len(SHAPES[p["kind"]])]]

    def fits(self, piece):
        for x, y in self.cells(piece):
            if x < 0 or x >= BOARD_W or y < 0 or y >= BOARD_H:
                return False
            if self.board[y][x] is not None:
                return False
        return True

    def _try(self, **delta):
        cand = dict(self.cur)
        cand.update({k: cand[k] + v for k, v in delta.items()})
        if self.fits(cand):
            self.cur = cand
            return True
        return False

    def move(self, dx):
        return self._try(x=dx)

    def rotate(self, direction=1):
        cand = dict(self.cur)
        cand["rot"] = (cand["rot"] + direction) % len(SHAPES[cand["kind"]])
        for kick in (0, -1, 1, -2, 2):  # simple wall kicks
            kicked = dict(cand, x=cand["x"] + kick)
            if self.fits(kicked):
                self.cur = kicked
                return True
        return False

    def soft_drop(self):
        if self._try(y=1):
            return True
        self._lock()
        return False

    def hard_drop(self):
        while self._try(y=1):
            self.score += 2
        self._lock()

    def ghost(self):
        g = dict(self.cur)
        while self.fits(dict(g, y=g["y"] + 1)):
            g["y"] += 1
        return g

    def _lock(self):
        for x, y in self.cells():
            self.board[y][x] = self.cur["kind"]
        cleared = self._clear_lines()
        if cleared:
            self.lines += cleared
            self.score += SCORES[cleared] * self.level
            self.level = 1 + self.lines // LEVEL_LINES
        self.cur = self.nxt
        self.nxt = self._next_piece()
        if not self.fits(self.cur):
            self.over = True

    def _clear_lines(self):
        keep = [row for row in self.board if any(c is None for c in row)]
        cleared = BOARD_H - len(keep)
        while len(keep) < BOARD_H:
            keep.insert(0, [None] * BOARD_W)
        self.board = keep
        return cleared

    def tick_seconds(self):
        return max(0.08, TICK_BASE * (0.85 ** (self.level - 1)))


# ----------------------------- curses front-end ----------------------------

def draw(stdscr, g, paused, deadline):
    stdscr.erase()
    h, w = stdscr.getmaxyx()
    ox = max(0, (w - (BOARD_W * 2 + 18)) // 2)
    oy = max(0, (h - (BOARD_H + 2)) // 2)

    def put(y, x, s, attr=0):
        try:
            stdscr.addstr(y, x, s, attr)
        except curses.error:
            pass

    # frame
    put(oy - 1, ox, "┌" + "─" * (BOARD_W * 2) + "┐")
    for y in range(BOARD_H):
        put(oy + y, ox, "│")
        put(oy + y, ox + BOARD_W * 2 + 1, "│")
    put(oy + BOARD_H, ox, "└" + "─" * (BOARD_W * 2) + "┘")

    # settled blocks
    for y in range(BOARD_H):
        for x in range(BOARD_W):
            k = g.board[y][x]
            if k:
                put(oy + y, ox + 1 + x * 2, "██", curses.color_pair(COLORS[k]))

    if not g.over:
        # ghost piece
        for x, y in g.cells(g.ghost()):
            if g.board[y][x] is None:
                put(oy + y, ox + 1 + x * 2, "░░", curses.A_DIM)
        # current piece
        for x, y in g.cells():
            put(oy + y, ox + 1 + x * 2, "██",
                curses.color_pair(COLORS[g.cur["kind"]]) | curses.A_BOLD)

    # sidebar
    sx = ox + BOARD_W * 2 + 4
    put(oy, sx, f"score  {g.score}")
    put(oy + 1, sx, f"lines  {g.lines}")
    put(oy + 2, sx, f"level  {g.level}")
    put(oy + 4, sx, "next")
    for cx, cy in SHAPES[g.nxt["kind"]][0]:
        put(oy + 5 + cy, sx + cx * 2, "██", curses.color_pair(COLORS[g.nxt["kind"]]))
    if deadline:
        left = max(0, int(deadline - time.time()))
        put(oy + 9, sx, f"break  {left // 60}:{left % 60:02d}")
    put(oy + BOARD_H - 1, sx, "q quit  p pause")

    if paused:
        put(oy + BOARD_H // 2, ox + BOARD_W - 4, "  PAUSED  ", curses.A_REVERSE)
    if g.over:
        put(oy + BOARD_H // 2 - 1, ox + BOARD_W - 5, "  GAME OVER  ", curses.A_REVERSE)
        put(oy + BOARD_H // 2 + 1, ox + BOARD_W - 6, " r restart, q quit ")
    stdscr.refresh()


def main(stdscr, minutes=0):
    curses.curs_set(0)
    stdscr.nodelay(True)
    curses.start_color()
    curses.use_default_colors()
    for i in range(1, 8):
        curses.init_pair(i, i, -1)

    g = Game()
    paused = False
    deadline = time.time() + minutes * 60 if minutes else None
    last_fall = time.time()
    zen = random.choice(ZEN)

    while True:
        draw(stdscr, g, paused, deadline)
        h, w = stdscr.getmaxyx()
        try:
            stdscr.addstr(h - 1, max(0, (w - len(zen)) // 2), zen, curses.A_DIM)
        except curses.error:
            pass

        key = stdscr.getch()
        if key in (ord("q"), 27):
            return g.score
        if g.over:
            if key == ord("r"):
                g = Game()
                last_fall = time.time()
            time.sleep(0.05)
            continue
        if key == ord("p"):
            paused = not paused
        if paused:
            time.sleep(0.05)
            continue
        if key == curses.KEY_LEFT:
            g.move(-1)
        elif key == curses.KEY_RIGHT:
            g.move(1)
        elif key in (curses.KEY_UP, ord("x")):
            g.rotate(1)
        elif key == ord("z"):
            g.rotate(-1)
        elif key == curses.KEY_DOWN:
            g.soft_drop()
            g.score += 1
        elif key == ord(" "):
            g.hard_drop()

        if time.time() - last_fall >= g.tick_seconds():
            g.soft_drop()
            last_fall = time.time()

        if deadline and time.time() > deadline and not g.over:
            return g.score  # break time is over, back to work

        time.sleep(0.01)


if __name__ == "__main__":
    minutes = 0
    if "--minutes" in sys.argv:
        try:
            minutes = float(sys.argv[sys.argv.index("--minutes") + 1])
        except (IndexError, ValueError):
            pass
    try:
        score = curses.wrapper(main, minutes)
        print(f"break over — score: {score}. back to the Do realm 🧘")
    except KeyboardInterrupt:
        pass
