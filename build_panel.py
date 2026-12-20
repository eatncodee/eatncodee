#!/usr/bin/env python3
"""Render the profile panel SVGs: artwork on top, a fixed-width terminal grid below.

Edit the content below and run `python build_panel.py` to re-render both themes.
The artwork comes from art/ (see make_art.py). The stats already in the SVGs are
kept; `update_stats.py` passes fresh ones.
"""

from __future__ import annotations

import calendar
import os
import re
from datetime import date, datetime
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo
from xml.sax.saxutils import escape

import make_art

# Alignment relies on every line being exactly this many characters, so the
# layout holds in any monospace font the viewer happens to have.
WIDTH = 60
FONT_SIZE = 14
LINE_HEIGHT = 18
PADDING = 24
# Wide enough that, on a 1080p screen, the text starts just below the fold.
SECTION_GAP = 60

# The artwork sits above the text rather than beside it: GitHub scales README
# images down to its ~846px column, and side by side everything became tiny.
# Keep the panel narrow so it is shown at (or above) full size.
# The width is fixed rather than derived from FONT_SIZE: GitHub stretches the
# image to its column, so a narrower panel would just be enlarged back and the
# text would look no smaller. Changing FONT_SIZE alone changes the text's size.
CONTENT_WIDTH = 576
PANEL_WIDTH = 2 * PADDING + CONTENT_WIDTH
TEXT_X = PADDING + round((CONTENT_WIDTH - WIDTH * FONT_SIZE * 0.6) / 2)

# Widest line in art/*.txt; tests fail if the artwork outgrows it.
ART_COLUMNS = 89
# Sized so the plate section (padding + art + gap) stays within
# ART_SECTION_MAX_HEIGHT: shown at ~1.36x in GitHub's ~846px column, that keeps
# the whole plate above the fold of a 1080p screen and the text on the next scroll.
ART_SECTION_MAX_HEIGHT = 546
ART_FONT_SIZE = 9.6
ART_LINE_HEIGHT = round(ART_FONT_SIZE * 1.15, 2)
ART_X = PADDING + round((CONTENT_WIDTH - ART_COLUMNS * ART_FONT_SIZE * 0.6) / 2)

THEMES = {
    Path("dark_mode.svg"): (
        ".bg{fill:#161b22}.fg{fill:#c9d1d9}.key{fill:#ffa657}.value{fill:#a5d6ff}"
        ".muted{fill:#616e7f}.plus{fill:#3fb950}.minus{fill:#f85149}.dim{fill:#7d8590}.link{stroke:#a5d6ff}.name{stroke:#ffa657}"
    ),
    Path("light_mode.svg"): (
        ".bg{fill:#f6f8fa}.fg{fill:#24292f}.key{fill:#953800}.value{fill:#0a3069}"
        ".muted{fill:#c2cfde}.plus{fill:#1a7f37}.minus{fill:#cf222e}.dim{fill:#8c959f}.link{stroke:#0a3069}.name{stroke:#953800}"
    ),
}
ART = {
    Path("dark_mode.svg"): Path("art/dish_dark.txt"),
    Path("light_mode.svg"): Path("art/dish_light.txt"),
}

TITLE = "rudraksh@build"


def birth_date() -> date:
    """Read BIRTH_DATE (YYYY-MM-DD) from the environment, falling back to .env."""
    # Kept out of this public repo on purpose: CI passes it from a repo secret.
    value = os.environ.get("BIRTH_DATE")
    env_file = Path(".env")
    if not value and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, _, raw = line.partition("=")
            if key.strip() == "BIRTH_DATE":
                value = raw.strip().strip("'\"")
    if not value:
        raise RuntimeError("BIRTH_DATE is not set; add it to .env or the environment")
    return date.fromisoformat(value)


def plural(count: int, unit: str) -> str:
    return f"{count} {unit}{'' if count == 1 else 's'}"


def uptime(today: date, born: date | None = None) -> str:
    born = born or birth_date()
    years = today.year - born.year
    months = today.month - born.month
    days = today.day - born.day
    if days < 0:
        months -= 1
        previous_month = today.month - 1 or 12
        previous_year = today.year if today.month > 1 else today.year - 1
        days += calendar.monthrange(previous_year, previous_month)[1]
    if months < 0:
        years -= 1
        months += 12
    return f"{plural(years, 'year')}, {plural(months, 'month')}, {plural(days, 'day')}"


# Each section is a list of groups; groups are separated by a lone "." line.
# A value may be a function of today's date, re-evaluated on every render.
SECTIONS: list[tuple[str | None, list[list[tuple[str, str | Callable[[date], str]]]]]] = [
    (None, [
        [
            ("OS", "Linux, Windows"),
            ("Uptime", uptime),
            ("Role", "AI SDE"),
            ("Kernel", "Applied AI, Backend Engineering, System Design"),
        ],
        [
            ("Languages.Programming", "Python, TypeScript, C++"),
            ("Languages.Human", "English, Hindi, Punjabi"),
        ],
        [
            ("Status", "Shipping"),
            ("Focus", "Always Learning, Always Building"),
            ("Stack", "Decided by the problem, not the trend"),
        ],
    ]),
    ("Work", [[
        ("Now", "Trovex AI"),
        ("Before", "GyanX · WittingAI · SHODH"),
    ]]),
    ("Projects", [[
        ("Contextly", "RAG that never makes things up"),
        ("Conversly", "Talks back in real time, stops when you do"),
    ]]),
    ("Contact", [[
        ("Email", "rudrakshgulati5@gmail.com"),
        ("LinkedIn", "rudraksh05"),
        ("LeetCode", "eat_n_code"),
    ]]),
]

# GitHub shows the panel as an image, so links inside the SVG never fire. These
# rows are cut into their own strips and README.md wraps each strip in a link.
LINKS = {
    "Contextly": "https://github.com/eatncodee/Contextly",
    # Private repo: visitors get a 404 until it is made public. Linked by choice.
    "Conversly": "https://github.com/eatncodee/Conversly",
    "Email": "mailto:rudrakshgulati5@gmail.com",
    "LinkedIn": "https://www.linkedin.com/in/rudraksh05",
    "LeetCode": "https://leetcode.com/u/eat_n_code/",
}
# These rows are underlined under their name rather than their value.
NAME_LINKS = {"Contextly", "Conversly"}

STAT_IDS = (
    "repo_data", "contrib_data", "star_data", "commit_data",
    "follower_data", "starred_data", "following_data", "loc_data", "loc_add", "loc_del",
    "lc_all", "lc_easy", "lc_medium", "lc_hard",
)

# Character column where " | " starts on the two-column stats rows.
STATS_PIPE_COLUMN = 34

Segment = tuple[str, str] | tuple[str, str, str]  # (class, text[, id])
Line = list[Segment]


def dots(width: int) -> Segment:
    """Dot leader filling `width` characters, padded by a space on each side."""
    text = " " + "." * (width - 2) + " " if width >= 3 else " " * max(width, 1)
    return ("muted", text)


def line_length(line: Line) -> int:
    return sum(len(segment[1]) for segment in line)


def pad_to(line: Line, width: int, insert_at: int) -> Line:
    """Insert a dot leader at `insert_at` so the line is `width` characters."""
    return line[:insert_at] + [dots(width - line_length(line))] + line[insert_at:]


def rule(label: str) -> Line:
    text = label + " "
    return [("fg", text), ("muted", "─" * (WIDTH - len(text)))]


def row(key: str, value: str) -> Line:
    line: Line = [("muted", ". "), ("key", key), ("muted", ":"), ("value", value)]
    if line_length(line) + 1 > WIDTH:
        raise ValueError(f"Row for {key!r} is longer than {WIDTH} characters")
    return pad_to(line, WIDTH, 3)


def stat(stats: dict[str, int], key: str, cls: str = "value") -> Segment:
    return (cls, f"{stats[key]:,}", key)


def stats_lines(stats: dict[str, int]) -> list[Line]:
    def two_columns(left: Line, right: Line) -> Line:
        left = pad_to(left, STATS_PIPE_COLUMN, 3)
        right = [("muted", " | ")] + right
        return left + pad_to(right, WIDTH - STATS_PIPE_COLUMN, 3)

    repos = two_columns(
        [("muted", ". "), ("key", "Repos"), ("muted", ":"), stat(stats, "repo_data"),
         ("muted", " {"), ("key", "Contributed"), ("muted", ": "),
         stat(stats, "contrib_data"), ("muted", "}")],
        [("key", "Stars"), ("muted", ":"), stat(stats, "star_data")],
    )
    commits = two_columns(
        [("muted", ". "), ("key", "Commits"), ("muted", ":"), stat(stats, "commit_data")],
        [("key", "Followers"), ("muted", ":"), stat(stats, "follower_data")],
    )
    starred = two_columns(
        [("muted", ". "), ("key", "Starred"), ("muted", ":"), stat(stats, "starred_data")],
        [("key", "Following"), ("muted", ":"), stat(stats, "following_data")],
    )
    loc = pad_to(
        [("muted", ". "), ("key", "Lines of Code on GitHub"), ("muted", ":"),
         stat(stats, "loc_data"), ("muted", " ("), ("plus", "+"),
         stat(stats, "loc_add", "plus"), ("muted", ", "), ("minus", "-"),
         stat(stats, "loc_del", "minus"), ("muted", ")")],
        WIDTH, 3,
    )
    return [repos, commits, starred, loc]


def leetcode_line(stats: dict[str, int]) -> Line:
    return pad_to(
        [("muted", ". "), ("key", "Solved"), ("muted", ":"), stat(stats, "lc_all"),
         ("muted", " ("), ("key", "Easy"), ("muted", " "), stat(stats, "lc_easy"),
         ("muted", " · "), ("key", "Medium"), ("muted", " "), stat(stats, "lc_medium"),
         ("muted", " · "), ("key", "Hard"), ("muted", " "), stat(stats, "lc_hard"),
         ("muted", ")")],
        WIDTH, 3,
    )


def build_lines(stats: dict[str, int], today: date) -> list[Line]:
    lines: list[Line] = [rule(TITLE)]
    for heading, groups in SECTIONS:
        if heading:
            lines += [[], rule(f"- {heading}")]
        for index, group in enumerate(groups):
            if index:
                lines.append([("muted", ".")])
            lines += [row(key, value(today) if callable(value) else value)
                      for key, value in group]
    lines += [[], rule("- GitHub Stats")] + stats_lines(stats)
    lines += [[], rule("- LeetCode"), leetcode_line(stats)]
    return lines


def render_line(line: Line, y: int) -> str:
    parts = []
    for segment in line:
        cls, text = segment[0], escape(segment[1])
        id_attr = f' id="{segment[2]}"' if len(segment) == 3 else ""
        parts.append(f'<tspan class="{cls}"{id_attr}>{text}</tspan>')
    return f'<tspan x="{TEXT_X}" y="{y}">{"".join(parts)}</tspan>'


def layout(art_rows: int, text_rows: int) -> tuple[float, float]:
    """Return the first text baseline and the panel height."""
    text_top = PADDING + art_rows * ART_LINE_HEIGHT + SECTION_GAP + FONT_SIZE
    height = text_top + (text_rows - 1) * LINE_HEIGHT + PADDING
    return text_top, round(height)


WORDMARK_GLYPHS = set("█╗╔═║╚╝")
# Columns before the plate hold the fork; columns after it hold the knife.
PLATE_COLUMNS = range(make_art.FORK_GUTTER, make_art.FORK_GUTTER + make_art.plate("x")[1])


def art_class(char: str, line: str, row: int, column: int, rows: int) -> str:
    """Colour for one artwork character; the plate rim keeps the default colour."""
    if char == " ":
        return ""
    if row < len(make_art.STEAM):
        return "dim"
    if row >= rows - 1:
        return "dim"  # sign-off line
    if row >= rows - 1 - len(make_art.CARD) - 1:
        # Menu card: border glyphs dim, the words bright. The border rows use "'"
        # too, so an apostrophe is only text on a row that has letters.
        if char in "~*{}.-" or (char == "'" and not any(c.isalpha() for c in line)):
            return "dim"
        return "value"
    if make_art.CHEF_TAG in line:
        start = line.index(make_art.CHEF_TAG)
        if start <= column < start + len(make_art.CHEF_TAG):
            return "dim" if column < start + len(make_art.CHEF) else "value"
    if char in WORDMARK_GLYPHS:
        return "key"
    if column not in PLATE_COLUMNS:
        return "value"  # fork and knife
    if char in "{}n":
        return "value"  # the { n } between EAT and CODEE
    return ""


def art_spans(line: str, row: int, rows: int) -> str:
    parts, run, run_class = [], "", None
    for column, char in enumerate(line):
        cls = art_class(char, line, row, column, rows)
        if char == " " and run_class is not None:
            cls = run_class  # spaces join the current run instead of splitting it
        if cls != run_class and run:
            parts.append((run_class, run))
            run = ""
        run_class = cls
        run += char
    if run:
        parts.append((run_class, run))
    return "".join(
        f'<tspan class="{cls}">{escape(text)}</tspan>' if cls else escape(text)
        for cls, text in parts
    )


def render_art(art: list[str]) -> str:
    first_y = PADDING + ART_LINE_HEIGHT * 0.8
    spans = "\n".join(
        f'<tspan x="{ART_X}" y="{first_y + index * ART_LINE_HEIGHT:.1f}">'
        f'{art_spans(line, index, len(art))}</tspan>'
        for index, line in enumerate(art) if line
    )
    return f'<text class="fg" font-size="{ART_FONT_SIZE}">\n{spans}\n</text>'


def render_svg(style: str, art: list[str], stats: dict[str, int], today: date,
               crop: tuple[int, int] | None = None) -> str:
    """Render the panel, or only the band of it between crop=(top, bottom)."""
    lines = build_lines(stats, today)
    text_top, height = layout(len(art), len(lines))
    top, bottom = crop or (0, height)
    body = "\n".join(
        render_line(line, round(text_top + index * LINE_HEIGHT))
        for index, line in enumerate(lines) if line
    )
    art_svg = f"{render_art(art)}\n" if top < PADDING + len(art) * ART_LINE_HEIGHT else ""
    return (
        "<?xml version='1.0' encoding='utf-8'?>\n"
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{PANEL_WIDTH}" height="{bottom - top}" '
        f'viewBox="0 {top} {PANEL_WIDTH} {bottom - top}" '
        f"font-family=\"Consolas, 'Courier New', monospace\" font-size=\"{FONT_SIZE}\">\n"
        f"<style>\n{style}\ntext,tspan{{white-space:pre}}"
        f".link{{stroke-width:1;stroke-dasharray:2 2;opacity:.6}}\n</style>\n"
        f'<rect class="bg" width="{PANEL_WIDTH}" height="{height}" rx="16" />\n'
        f"{art_svg}"
        f'<text class="fg">\n{body}\n</text>\n'
        f"{link_underlines(lines, text_top)}"
        "</svg>\n"
    )


# A text row's band runs from this far above its baseline to LINE_HEIGHT below
# that, so consecutive linked rows share edges and the strips tile exactly.
ROW_ASCENT = 13


def link_key(line: Line) -> str | None:
    text = "".join(segment[1] for segment in line)
    return next((key for key in LINKS if text.startswith(f". {key}:")), None)


# Below the baseline: under the value's glyphs, but inside the row's strip,
# which ends LINE_HEIGHT - ROW_ASCENT (5px) below the baseline.
LINK_UNDERLINE_OFFSET = 4


def link_underlines(lines: list[Line], text_top: float) -> str:
    """Dotted underlines that mark the linked rows as clickable."""
    char_width = FONT_SIZE * 0.6
    underlines = []
    for index, line in enumerate(lines):
        key = link_key(line)
        if key:
            y = round(text_top + index * LINE_HEIGHT) + LINK_UNDERLINE_OFFSET
            if key in NAME_LINKS:
                first, length, cls = len(". "), len(key), "link name"
            else:
                first, length, cls = WIDTH - len(line[-1][1]), len(line[-1][1]), "link"
            start = TEXT_X + first * char_width
            end = start + length * char_width
            underlines.append(f'<line class="{cls}" x1="{start:.1f}" y1="{y}" x2="{end:.1f}" y2="{y}" />\n')
    return "".join(underlines)


def strips(art_rows: int, lines: list[Line]) -> list[tuple[int, int, str | None]]:
    """Split the panel into (top, bottom, link key) bands that tile it exactly."""
    text_top, height = layout(art_rows, len(lines))
    cuts, bands = {0, height}, {}
    for index, line in enumerate(lines):
        key = link_key(line)
        if key:
            top = round(text_top + index * LINE_HEIGHT) - ROW_ASCENT
            band = (top, top + LINE_HEIGHT)
            cuts.update(band)
            bands[band] = key
    edges = sorted(cuts)
    return [(top, bottom, bands.get((top, bottom))) for top, bottom in zip(edges, edges[1:])]


STRIP_DIR = Path("strips")
RAW_BASE = "https://raw.githubusercontent.com/eatncodee/eatncodee/main"
README = Path("README.md")
ALT = "Rudraksh Gulati — backend and AI engineer"


def render_readme(bands: list[tuple[int, int, str | None]], version: str) -> str:
    # align="left" floats each strip: inline images would leave a few pixels of
    # line gap between strips, which shows as seams across the card.
    parts = []
    for number, (_, _, key) in enumerate(bands, 1):
        dark, light = (f"{RAW_BASE}/{STRIP_DIR}/{path.stem}-{number}.svg?v={version}"
                       for path in THEMES)
        alt = key or (ALT if number == 1 else "")
        picture = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{dark}">'
                   f'<img align="left" width="100%" alt="{alt}" src="{light}"></picture>')
        parts.append(f'<a href="{LINKS[key]}">{picture}</a>' if key else picture)
    return "\n".join(parts) + "\n"


def readme_version() -> str:
    """The run that built the panel; the image URLs change with it to bust GitHub's image cache."""
    if os.environ.get("PANEL_VERSION"):
        return os.environ["PANEL_VERSION"]
    match = re.search(r"\?v=(\w+)", README.read_text(encoding="utf-8")) if README.exists() else None
    return match.group(1) if match else "0"


def read_stats(svg: str) -> dict[str, int]:
    stats = {}
    for key in STAT_IDS:
        match = re.search(rf'id="{key}">([\d,]+)<', svg)
        if not match:
            raise RuntimeError(f"Stat {key!r} not found in SVG")
        stats[key] = int(match.group(1).replace(",", ""))
    return stats


def today_ist() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def write_panels(stats: dict[str, int] | None = None, today: date | None = None) -> None:
    today = today or today_ist()
    STRIP_DIR.mkdir(exist_ok=True)
    bands = []
    for path, style in THEMES.items():
        current = path.read_text(encoding="utf-8")
        values = stats if stats is not None else read_stats(current)
        art = ART[path].read_text(encoding="utf-8").splitlines()
        path.write_text(render_svg(style, art, values, today), encoding="utf-8")
        bands = strips(len(art), build_lines(values, today))
        written = set()
        for number, (top, bottom, _) in enumerate(bands, 1):
            strip = STRIP_DIR / f"{path.stem}-{number}.svg"
            strip.write_text(render_svg(style, art, values, today, (top, bottom)), encoding="utf-8")
            written.add(strip)
        for stale in set(STRIP_DIR.glob(f"{path.stem}-*.svg")) - written:
            stale.unlink()
    README.write_text(render_readme(bands, readme_version()), encoding="utf-8")


if __name__ == "__main__":
    write_panels()
