import os
import sys
import unittest
from unittest import mock
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build_panel  # noqa: E402
import make_art  # noqa: E402

SMALL = {
    "repo_data": 6, "contrib_data": 6, "star_data": 3, "commit_data": 150,
    "follower_data": 8, "starred_data": 18, "following_data": 7, "loc_data": 14799, "loc_add": 17917, "loc_del": 3118,
    "lc_all": 541, "lc_easy": 197, "lc_medium": 316, "lc_hard": 28,
}
LARGE = {
    "repo_data": 120, "contrib_data": 245, "star_data": 4321, "commit_data": 25000,
    "follower_data": 1500, "starred_data": 2500, "following_data": 900, "loc_data": 1234567, "loc_add": 2345678, "loc_del": 111111,
    "lc_all": 3210, "lc_easy": 900, "lc_medium": 1800, "lc_hard": 510,
}
TODAY = date(2026, 12, 4)
BORN = date(2000, 3, 15)  # fictional; the real date lives only in .env / secrets
os.environ["BIRTH_DATE"] = BORN.isoformat()


class BuildPanelTests(unittest.TestCase):
    def test_every_line_fills_the_grid(self):
        for stats in (SMALL, LARGE):
            for line in build_panel.build_lines(stats, TODAY):
                if line and line != [("muted", ".")]:
                    self.assertEqual(build_panel.line_length(line), build_panel.WIDTH, line)

    def test_stats_pipes_stay_in_one_column(self):
        for stats in (SMALL, LARGE):
            repos, commits, starred, _ = build_panel.stats_lines(stats)
            for line in (repos, commits, starred):
                text = "".join(segment[1] for segment in line)
                self.assertEqual(text.index(" | "), build_panel.STATS_PIPE_COLUMN)

    def test_overlong_row_is_rejected(self):
        with self.assertRaises(ValueError):
            build_panel.row("Key", "x" * build_panel.WIDTH)

    def test_rendered_svg_is_valid_and_round_trips_stats(self):
        svg = build_panel.render_svg(".bg{}", ["a&b <plate>", "", "███"], LARGE, TODAY)
        ET.fromstring(svg.split("\n", 1)[1])
        self.assertEqual(build_panel.read_stats(svg), LARGE)
        self.assertIn("a&amp;b &lt;plate&gt;", svg)

    def test_artwork_fits_the_panel_width(self):
        for art_path in build_panel.ART.values():
            art = (ROOT / art_path).read_text(encoding="utf-8").splitlines()
            self.assertLessEqual(max(map(len, art)), build_panel.ART_COLUMNS, art_path)
        art_width = build_panel.ART_COLUMNS * build_panel.ART_FONT_SIZE * 0.6
        self.assertLessEqual(art_width, build_panel.PANEL_WIDTH - 2 * build_panel.PADDING + 1)

    def test_text_starts_below_the_artwork(self):
        art_rows, text_rows = 45, 25
        text_top, height = build_panel.layout(art_rows, text_rows)
        art_bottom = build_panel.PADDING + art_rows * build_panel.ART_LINE_HEIGHT
        self.assertGreater(text_top - build_panel.FONT_SIZE, art_bottom)
        self.assertGreater(height, text_top + (text_rows - 1) * build_panel.LINE_HEIGHT)

    def test_plate_section_fits_above_the_fold(self):
        for art_path in build_panel.ART.values():
            rows = len((ROOT / art_path).read_text(encoding="utf-8").splitlines())
            text_top, _ = build_panel.layout(rows, 1)
            section = text_top - build_panel.FONT_SIZE - build_panel.SECTION_GAP
            self.assertLessEqual(section, build_panel.ART_SECTION_MAX_HEIGHT, art_path)

    def test_text_grid_fits_the_panel(self):
        grid_width = build_panel.WIDTH * build_panel.FONT_SIZE * 0.6
        self.assertGreaterEqual(build_panel.TEXT_X, build_panel.PADDING)
        self.assertLessEqual(build_panel.TEXT_X + grid_width, build_panel.PANEL_WIDTH - build_panel.PADDING + 1)

    def test_artwork_colour_regions(self):
        art = (ROOT / "art" / "dish_dark.txt").read_text(encoding="utf-8").splitlines()
        rows = len(art)
        cls = lambda r, c: build_panel.art_class(art[r][c], art[r], r, c, rows)
        word_row = next(r for r, line in enumerate(art) if "█" in line)
        self.assertEqual(cls(word_row, art[word_row].index("█")), "key")
        fork_row = next(r for r, line in enumerate(art) if line.startswith(" | | | |"))
        self.assertEqual(cls(fork_row, 1), "value")
        rim_col = next(c for c in build_panel.PLATE_COLUMNS if art[fork_row][c] in "@%#*+=-:")
        self.assertEqual(cls(fork_row, rim_col), "")
        self.assertEqual(cls(0, art[0].index("(")), "dim")

    def test_chef_tag_sits_inside_the_plate_under_the_wordmark(self):
        art = (ROOT / "art" / "dish_dark.txt").read_text(encoding="utf-8").splitlines()
        tag_row = next(r for r, line in enumerate(art) if make_art.CHEF_TAG in line)
        last_word_row = max(r for r, line in enumerate(art) if "█" in line)
        self.assertGreater(tag_row, last_word_row)
        start = art[tag_row].index(make_art.CHEF_TAG)
        self.assertIn(start, build_panel.PLATE_COLUMNS)
        self.assertIn(start + len(make_art.CHEF_TAG) - 1, build_panel.PLATE_COLUMNS)
        cls = lambda c: build_panel.art_class(art[tag_row][c], art[tag_row], tag_row, c, len(art))
        self.assertEqual(cls(start), "dim")
        self.assertEqual(cls(start + len(make_art.CHEF)), "value")

    def test_projects_section_sits_between_work_and_contact(self):
        text = ["".join(s[1] for s in line) for line in build_panel.build_lines(SMALL, TODAY)]
        headings = [t.split(" ─")[0] for t in text if t.startswith("- ")]
        self.assertEqual(headings[:3], ["- Work", "- Projects", "- Contact"])
        joined = "\n".join(text)
        self.assertIn("Contextly", joined)
        self.assertIn("Conversly", joined)

    def bands(self):
        art = (ROOT / "art" / "dish_dark.txt").read_text(encoding="utf-8").splitlines()
        lines = build_panel.build_lines(SMALL, TODAY)
        return art, lines, build_panel.strips(len(art), lines)

    def test_strips_tile_the_whole_panel(self):
        art, lines, bands = self.bands()
        _, height = build_panel.layout(len(art), len(lines))
        self.assertEqual(bands[0][0], 0)
        self.assertEqual(bands[-1][1], height)
        for (_, bottom, _), (top, _, _) in zip(bands, bands[1:]):
            self.assertEqual(bottom, top)

    def test_each_link_gets_the_strip_holding_its_row(self):
        art, lines, bands = self.bands()
        text_top, _ = build_panel.layout(len(art), len(lines))
        linked = {key: (top, bottom) for top, bottom, key in bands if key}
        self.assertEqual(set(linked), set(build_panel.LINKS))
        for index, line in enumerate(lines):
            key = build_panel.link_key(line)
            if key:
                baseline = round(text_top + index * build_panel.LINE_HEIGHT)
                top, bottom = linked[key]
                # The whole glyph box (descenders included) stays inside its strip.
                self.assertLessEqual(top, baseline - build_panel.FONT_SIZE + 1)
                self.assertGreaterEqual(bottom, baseline + 4)

    def test_cropped_strip_is_valid_and_skips_the_art_below_it(self):
        art, lines, bands = self.bands()
        style = next(iter(build_panel.THEMES.values()))
        top, bottom, _ = bands[1]
        svg = build_panel.render_svg(style, art, SMALL, TODAY, (top, bottom))
        root = ET.fromstring(svg.split("\n", 1)[1])
        self.assertEqual(root.get("viewBox"), f"0 {top} {build_panel.PANEL_WIDTH} {bottom - top}")
        self.assertNotIn("█", svg)
        self.assertIn("█", build_panel.render_svg(style, art, SMALL, TODAY, bands[0][:2]))

    def test_linked_values_are_underlined_inside_their_strips(self):
        art, lines, bands = self.bands()
        style = next(iter(build_panel.THEMES.values()))
        root = ET.fromstring(build_panel.render_svg(style, art, SMALL, TODAY).split("\n", 1)[1])
        underlines = [el for el in root if el.tag.endswith("line")]
        linked = {key: (top, bottom) for top, bottom, key in bands if key}
        self.assertEqual(len(underlines), len(linked))
        char = build_panel.FONT_SIZE * 0.6
        for underline, (key, (top, bottom)) in zip(underlines, linked.items()):
            y = float(underline.get("y1"))
            self.assertTrue(top < y - 0.5 and y + 0.5 < bottom, key)
            if key in build_panel.NAME_LINKS:
                first, length = len(". "), len(key)
            else:
                value = next(v for _, groups in build_panel.SECTIONS for group in groups
                             for k, v in group if k == key)
                first, length = build_panel.WIDTH - len(value), len(value)
            self.assertAlmostEqual(float(underline.get("x1")), build_panel.TEXT_X + first * char, places=1, msg=key)
            self.assertAlmostEqual(float(underline.get("x2")), build_panel.TEXT_X + (first + length) * char, places=1, msg=key)

    def test_readme_links_each_contact_strip(self):
        _, _, bands = self.bands()
        readme = build_panel.render_readme(bands, "123")
        for number, (_, _, key) in enumerate(bands, 1):
            line = readme.splitlines()[number - 1]
            self.assertIn(f"strips/dark_mode-{number}.svg?v=123", line)
            self.assertIn(f"strips/light_mode-{number}.svg?v=123", line)
            self.assertIn('align="left"', line)
            if key:
                self.assertTrue(line.startswith(f'<a href="{build_panel.LINKS[key]}">'))
            else:
                self.assertNotIn("<a ", line)

    def test_readme_version_prefers_the_run_id(self):
        with mock.patch.dict(os.environ, {"PANEL_VERSION": "987"}):
            self.assertEqual(build_panel.readme_version(), "987")

    def test_both_themes_cut_into_the_same_strips(self):
        # README.md links strips by number for both themes, so the cuts must match.
        heights = {len((ROOT / path).read_text(encoding="utf-8").splitlines())
                   for path in build_panel.ART.values()}
        self.assertEqual(len(heights), 1)

    def test_panel_stays_narrow_enough_for_github(self):
        # GitHub's README column is ~846px; anything wider gets shrunk.
        self.assertLess(build_panel.PANEL_WIDTH, 846)

    def test_committed_artwork_matches_generator(self):
        for theme in make_art.SHADES:
            committed = (ROOT / "art" / f"dish_{theme}.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual([line.rstrip() for line in make_art.dish(theme)], committed, theme)

    def test_uptime_borrows_days_from_previous_month(self):
        self.assertEqual(build_panel.uptime(TODAY, BORN), "26 years, 8 months, 19 days")

    def test_uptime_on_birthday(self):
        self.assertEqual(build_panel.uptime(date(2026, 3, 15), BORN), "26 years, 0 months, 0 days")

    def test_uptime_borrows_across_new_year(self):
        self.assertEqual(build_panel.uptime(date(2027, 1, 4), BORN), "26 years, 9 months, 20 days")

    def test_uptime_uses_singular_units(self):
        self.assertEqual(build_panel.uptime(date(2026, 4, 16), BORN), "26 years, 1 month, 1 day")

    def test_uptime_row_is_rendered(self):
        text = "".join(s[1] for line in build_panel.build_lines(SMALL, TODAY) for s in line)
        self.assertIn("Uptime", text)
        self.assertIn("26 years, 8 months, 19 days", text)


if __name__ == "__main__":
    unittest.main()
