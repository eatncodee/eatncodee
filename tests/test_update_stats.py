import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import update_stats  # noqa: E402

RESPONSE = {"data": {"matchedUser": {"submitStatsGlobal": {"acSubmissionNum": [
    {"difficulty": "All", "count": 541}, {"difficulty": "Easy", "count": 197},
    {"difficulty": "Medium", "count": 316}, {"difficulty": "Hard", "count": 28},
]}}}}


class LeetCodeTests(unittest.TestCase):
    def test_parses_solved_counts(self):
        self.assertEqual(update_stats.parse_leetcode(RESPONSE),
                         {"lc_all": 541, "lc_easy": 197, "lc_medium": 316, "lc_hard": 28})

    def test_unknown_user_is_an_error(self):
        with self.assertRaises(RuntimeError):
            update_stats.parse_leetcode({"data": {"matchedUser": None}})

    def test_failure_keeps_previous_counts(self):
        ids = {"repo_data": 1, "contrib_data": 1, "star_data": 1, "commit_data": 1,
               "follower_data": 1, "starred_data": 1, "following_data": 1, "loc_data": 1, "loc_add": 1, "loc_del": 0,
               "lc_all": 500, "lc_easy": 1, "lc_medium": 2, "lc_hard": 3}
        svg = "".join(f'<tspan id="{key}">{value}</tspan>' for key, value in ids.items())
        with tempfile.TemporaryDirectory() as tmp:
            panel = Path(tmp) / "dark_mode.svg"
            panel.write_text(svg, encoding="utf-8")
            with mock.patch.object(update_stats, "fetch_leetcode", side_effect=OSError("blocked")), \
                    mock.patch.object(update_stats, "THEMES", {panel: ""}):
                self.assertEqual(update_stats.leetcode_stats(),
                                 {"lc_all": 500, "lc_easy": 1, "lc_medium": 2, "lc_hard": 3})


if __name__ == "__main__":
    unittest.main()
