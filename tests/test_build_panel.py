import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build_panel  # noqa: E402

SMALL = {
    "repo_data": 6, "contrib_data": 6, "star_data": 3, "commit_data": 150,
    "follower_data": 8, "loc_data": 14799, "loc_add": 17917, "loc_del": 3118,
}
LARGE = {
    "repo_data": 120, "contrib_data": 245, "star_data": 4321, "commit_data": 25000,
    "follower_data": 1500, "loc_data": 1234567, "loc_add": 2345678, "loc_del": 111111,
}


class BuildPanelTests(unittest.TestCase):
    def test_every_line_fills_the_grid(self):
        for stats in (SMALL, LARGE):
            for line in build_panel.build_lines(stats):
                if line and line != [("muted", ".")]:
                    self.assertEqual(build_panel.line_length(line), build_panel.WIDTH, line)

    def test_stats_pipes_stay_in_one_column(self):
        for stats in (SMALL, LARGE):
            repos, commits, _ = build_panel.stats_lines(stats)
            for line in (repos, commits):
                text = "".join(segment[1] for segment in line)
                self.assertEqual(text.index(" | "), build_panel.STATS_PIPE_COLUMN)

    def test_overlong_row_is_rejected(self):
        with self.assertRaises(ValueError):
            build_panel.row("Key", "x" * build_panel.WIDTH)

    def test_rendered_svg_is_valid_and_round_trips_stats(self):
        portrait = '<text x="24" y="30" class="fg" font-size="10">\n<tspan>a&amp;b</tspan>\n</text>'
        svg = build_panel.render_svg(".bg{}", portrait, LARGE)
        ET.fromstring(svg.split("\n", 1)[1])
        self.assertEqual(build_panel.read_stats(svg), LARGE)
        self.assertEqual(build_panel.read_portrait(svg), portrait)


if __name__ == "__main__":
    unittest.main()
