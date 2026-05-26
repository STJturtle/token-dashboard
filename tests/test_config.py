import json
import tempfile
import unittest
from pathlib import Path

from token_dashboard import (
    coerce_positive_int,
    load_config,
    write_html_report,
    write_json_report,
)


class ConfigTests(unittest.TestCase):
    def test_explicit_missing_config_path_raises_file_not_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.json"

            with self.assertRaises(FileNotFoundError):
                load_config(missing)

    def test_config_days_string_is_coerced_to_positive_int(self):
        self.assertEqual(coerce_positive_int("7", "days"), 7)

    def test_report_writers_create_member_json_and_html(self):
        data = {
            "2026-05-26": {
                "LOC": 3,
                "input_tokens": 10,
                "output_tokens": 5,
                "cache_read": 2,
                "cache_write": 1,
                "messages": 4,
            }
        }

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)

            json_path = write_json_report(out, "alice", data)
            html_path = write_html_report(out, "alice", data)

            self.assertEqual(json_path, out / "alice.json")
            self.assertEqual(json.loads(json_path.read_text()), data)
            self.assertEqual(html_path, out / "alice.html")
            html = html_path.read_text()
            self.assertIn("Token Dashboard", html)
            self.assertIn("alice", html)
            self.assertIn("2026-05-26", html)


if __name__ == "__main__":
    unittest.main()
