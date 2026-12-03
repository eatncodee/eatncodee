#!/usr/bin/env python3
"""Generate the panel artwork: the EAT {n} CODEE wordmark served on a plate.

Run `python make_art.py` to rewrite art/dish_dark.txt and art/dish_light.txt,
then `python build_panel.py` to re-render the SVGs.
"""

from __future__ import annotations

import math
from pathlib import Path

ART_DIR = Path("art")

# A monospace cell is about twice as tall as it is wide, so x distances are
# halved to keep the plate round.
ASPECT = 2.0
RIM_OUT, RIM_IN, WELL = 17.2, 14.6, 13.9

# Dense glyphs read as bright on the dark theme and as dark on the light one,
# so the light theme uses the ramp reversed to keep the lit side bright.
SHADES = {"dark": ".:-=+*#%@", "light": "@%#*+=-:."}

EAT = [
    "███████╗ █████╗ ████████╗",
    "██╔════╝██╔══██╗╚══██╔══╝",
    "█████╗  ███████║   ██║",
    "██╔══╝  ██╔══██║   ██║",
    "███████╗██║  ██║   ██║",
    "╚══════╝╚═╝  ╚═╝   ╚═╝",
]
CODEE = [
    " ██████╗ ██████╗ ██████╗ ███████╗███████╗",
    "██╔════╝██╔═══██╗██╔══██╗██╔════╝██╔════╝",
    "██║     ██║   ██║██║  ██║█████╗  █████╗",
    "██║     ██║   ██║██║  ██║██╔══╝  ██╔══╝",
    "╚██████╗╚██████╔╝██████╔╝███████╗███████╗",
    " ╚═════╝ ╚═════╝ ╚═════╝ ╚══════╝╚══════╝",
]
STEAM = [
    " (     )     (",
    "  )   (     ) ",
    " (     )   (  ",
    "  )   (     ) ",
]
CARD = [
    " .-~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~-. ",
    "{   ~*~  today's special  ·  fresh code  ~*~  }",
    " '-~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~-' ",
]
SIGN_OFF = "served hot, daily since 2025"
FORK_GUTTER = 9


def plate(shades: str) -> tuple[list[str], int]:
    height = int(RIM_OUT * 2) + 2
    width = int(RIM_OUT * 2 * ASPECT) + 4
    cy, cx = height / 2 - 0.5, width / 2 - 0.5
    grid = [[" "] * width for _ in range(height)]
    for y in range(height):
        for x in range(width):
            d = math.hypot((x - cx) / ASPECT, y - cy)
            light = (math.cos(math.atan2(y - cy, (x - cx) / ASPECT) + 2.4) + 1) / 2
            if RIM_IN < d <= RIM_OUT:
                band = (d - RIM_IN) / (RIM_OUT - RIM_IN)
                bevel = 1 - abs(band - 0.45) * 1.6
                v = 0.15 + 0.85 * (0.55 * light + 0.45 * bevel)
                grid[y][x] = shades[max(0, min(len(shades) - 1, int(v * len(shades))))]
            elif WELL < d <= RIM_IN and light < 0.5:
                grid[y][x] = "."

    wordmark = EAT + ["", "{ n }", ""] + CODEE
    top = int(cy) - len(wordmark) // 2
    for i, line in enumerate(wordmark):
        line = line.rstrip()
        x0 = int(cx) - 2 if line == "{ n }" else int(cx) - len(line) // 2
        for j, ch in enumerate(line):
            if ch != " ":
                grid[top + i][x0 + j] = ch
    return ["".join(row).rstrip() for row in grid], width


def with_cutlery(rows: list[str], width: int) -> list[str]:
    height = len(rows)
    fork = ["| | | |"] * 3 + ["\\_____/"] + ["  | |"] * (height - 11) + ["  \\_/"]
    knife = (["  _", " / |", "/  |", "|  |", "|  |", "|  |", "\\  |"]
             + [" | |"] * (height - 14) + [" \\_/"])
    out = []
    for i, row in enumerate(rows):
        f = fork[i - 3] if 0 <= i - 3 < len(fork) else ""
        k = knife[i - 3] if 0 <= i - 3 < len(knife) else ""
        out.append(f"{f:<{FORK_GUTTER}}{row:<{width}}   {k}".rstrip())
    while out and not out[0].strip():
        out.pop(0)
    return out


def dish(theme: str) -> list[str]:
    rows, width = plate(SHADES[theme])
    centre = FORK_GUTTER + width // 2

    def centred(block: list[str]) -> list[str]:
        pad = " " * max(0, centre - max(map(len, block)) // 2)
        return [pad + line for line in block]

    return (centred(STEAM) + with_cutlery(rows, width) + [""]
            + centred(CARD) + [""] + centred([SIGN_OFF]))


def main() -> None:
    ART_DIR.mkdir(exist_ok=True)
    for theme in SHADES:
        lines = [line.rstrip() for line in dish(theme)]
        (ART_DIR / f"dish_{theme}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
