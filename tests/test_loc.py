import unittest
import sqlite3
import tempfile
from pathlib import Path

from parsers.common import new_stats
from parsers.loc import _discover_claude_cwds, _filter_since, _parse_git_numstat, loc_counts_to_stats


class LocTests(unittest.TestCase):
    def test_parse_git_numstat_counts_source_changes_by_commit_day(self):
        output = "\n".join(
            [
                "__DATE__2026-05-25",
                "10\t2\tsrc/app.py",
                "4\t1\tweb/App.tsx",
                "9\t0\tREADME.md",
                "-\t-\tassets/logo.png",
                "__DATE__2026-05-26",
                "3\t7\tlib/main.go",
            ]
        )

        self.assertEqual(
            _parse_git_numstat(output),
            {
                "2026-05-25": 17,
                "2026-05-26": 10,
            },
        )

    def test_loc_counts_to_stats_uses_standard_stat_shape(self):
        expected = new_stats()
        expected["LOC"] = 12

        self.assertEqual(loc_counts_to_stats({"2026-05-25": 12}), {"2026-05-25": expected})

    def test_filter_since_removes_older_author_dates(self):
        self.assertEqual(
            _filter_since({"2026-02-24": 10, "2026-04-07": 20}, "2026-04-07"),
            {"2026-04-07": 20},
        )

    def test_discover_claude_cwds_prefers_dashboard_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            projects = root / "projects"
            projects.mkdir()
            db_path = root / "token-dashboard.db"
            with sqlite3.connect(db_path) as conn:
                conn.execute("CREATE TABLE messages (cwd TEXT, timestamp TEXT)")
                conn.execute(
                    "INSERT INTO messages VALUES (?, ?)",
                    ("/tmp/example-repo", "2026-05-26T10:00:00Z"),
                )

            self.assertEqual(_discover_claude_cwds(projects), {"/tmp/example-repo"})


if __name__ == "__main__":
    unittest.main()
