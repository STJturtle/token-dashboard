import json
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from parsers.antigravity import parse_antigravity_usage
from parsers.claude import parse_claude_usage
from parsers.codex import parse_codex_usage
from parsers.kiro import parse_kiro_usage
from parsers.kimi import parse_kimi_usage
from token_dashboard import (
    aggregate_stats,
    collect_usage,
    cutoff_for_days,
    filter_last_days,
    format_output,
)


def write_jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record) + "\n")


class ParserTests(unittest.TestCase):
    def test_claude_parser_reads_nested_usage(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            write_jsonl(
                base / "project" / "session.jsonl",
                [
                    {
                        "timestamp": "2026-04-30T17:56:49.574Z",
                        "type": "assistant",
                        "message": {
                            "usage": {
                                "input_tokens": 3,
                                "output_tokens": 217,
                                "cache_read_input_tokens": 11,
                                "cache_creation_input_tokens": 23,
                            }
                        },
                    },
                    {"timestamp": "2026-04-30T18:00:00Z", "type": "user"},
                ],
            )

            self.assertEqual(
                parse_claude_usage(base),
                {
                    "2026-04-30": {
                        "input_tokens": 3,
                        "output_tokens": 217,
                        "cache_read": 11,
                        "cache_write": 23,
                        "messages": 1,
                        "LOC": 0,
                    }
                },
            )

    def test_claude_parser_reads_dashboard_db_for_days_missing_from_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "projects"
            write_jsonl(
                base / "project" / "session.jsonl",
                [
                    {
                        "timestamp": "2026-04-10T10:00:00Z",
                        "message": {
                            "usage": {
                                "input_tokens": 1,
                                "output_tokens": 2,
                            }
                        },
                    },
                ],
            )
            db_path = root / "token-dashboard.db"
            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    """
                    CREATE TABLE messages (
                        uuid TEXT PRIMARY KEY,
                        timestamp TEXT NOT NULL,
                        input_tokens INTEGER NOT NULL DEFAULT 0,
                        output_tokens INTEGER NOT NULL DEFAULT 0,
                        cache_read_tokens INTEGER NOT NULL DEFAULT 0,
                        cache_create_5m_tokens INTEGER NOT NULL DEFAULT 0,
                        cache_create_1h_tokens INTEGER NOT NULL DEFAULT 0
                    )
                    """
                )
                conn.execute(
                    "INSERT INTO messages VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("db-only", "2026-04-08T10:00:00Z", 30, 40, 50, 60, 70),
                )
                conn.execute(
                    "INSERT INTO messages VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("same-day", "2026-04-10T10:00:00Z", 300, 400, 500, 600, 700),
                )

            self.assertEqual(
                parse_claude_usage(base),
                {
                    "2026-04-08": {
                        "input_tokens": 30,
                        "output_tokens": 40,
                        "cache_read": 50,
                        "cache_write": 130,
                        "messages": 1,
                        "LOC": 0,
                    },
                    "2026-04-10": {
                        "input_tokens": 1,
                        "output_tokens": 2,
                        "cache_read": 0,
                        "cache_write": 0,
                        "messages": 1,
                        "LOC": 0,
                    },
                },
            )

    def test_codex_parser_reads_token_usage_from_sqlite_log_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "logs_2.sqlite"
            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    "CREATE TABLE logs (ts INTEGER NOT NULL, feedback_log_body TEXT)"
                )
                conn.execute(
                    "INSERT INTO logs VALUES (?, ?)",
                    (
                        1779704315,
                        "turn.id=abc codex.turn.token_usage.input_tokens=102059 "
                        "codex.turn.token_usage.cached_input_tokens=71168 "
                        "codex.turn.token_usage.non_cached_input_tokens=30891 "
                        "codex.turn.token_usage.output_tokens=1691 "
                        "codex.turn.token_usage.reasoning_output_tokens=660 "
                        "codex.turn.token_usage.total_tokens=103750",
                    ),
                )

            self.assertEqual(
                parse_codex_usage(db_path),
                {
                    "2026-05-25": {
                        "input_tokens": 102059,
                        "output_tokens": 1691,
                        "cache_read": 71168,
                        "cache_write": 0,
                        "messages": 1,
                        "LOC": 0,
                    }
                },
            )

    def test_codex_parser_filters_by_since_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "logs_2.sqlite"
            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    "CREATE TABLE logs (ts INTEGER NOT NULL, feedback_log_body TEXT)"
                )
                conn.execute(
                    "INSERT INTO logs VALUES (?, ?)",
                    (
                        int(datetime(2026, 5, 24, 12, 0, 0).timestamp()),
                        "turn.id=old codex.turn.token_usage.input_tokens=1 "
                        "codex.turn.token_usage.output_tokens=2",
                    ),
                )
                conn.execute(
                    "INSERT INTO logs VALUES (?, ?)",
                    (
                        int(datetime(2026, 5, 25, 12, 0, 0).timestamp()),
                        "turn.id=new codex.turn.token_usage.input_tokens=10 "
                        "codex.turn.token_usage.cached_input_tokens=30 "
                        "codex.turn.token_usage.output_tokens=20",
                    ),
                )

            self.assertEqual(
                parse_codex_usage(db_path, since="2026-05-25"),
                {
                    "2026-05-25": {
                        "input_tokens": 10,
                        "output_tokens": 20,
                        "cache_read": 30,
                        "cache_write": 0,
                        "messages": 1,
                        "LOC": 0,
                    }
                },
            )

    def test_kimi_parser_counts_turns_and_reads_optional_usage(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            write_jsonl(
                base / "group" / "session" / "wire.jsonl",
                [
                    {
                        "timestamp": 1778785161.160291,
                        "message": {"type": "TurnBegin", "payload": {}},
                    },
                    {
                        "timestamp": 1778785162.160291,
                        "message": {
                            "type": "Usage",
                            "payload": {
                                "input_tokens": 5,
                                "output_tokens": 7,
                                "cache_read": 2,
                                "cache_write": 3,
                            },
                        },
                    },
                ],
            )

            self.assertEqual(
                parse_kimi_usage(base),
                {
                    "2026-05-15": {
                        "input_tokens": 5,
                        "output_tokens": 7,
                        "cache_read": 2,
                        "cache_write": 3,
                        "messages": 1,
                        "LOC": 0,
                    }
                },
            )

    def test_kiro_parser_reads_tokens_generated_sqlite(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "devdata.sqlite"
            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    """
                    CREATE TABLE tokens_generated (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        model TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        tokens_generated INTEGER NOT NULL,
                        tokens_prompt INTEGER NOT NULL DEFAULT 0,
                        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                conn.execute(
                    "INSERT INTO tokens_generated VALUES (?, ?, ?, ?, ?, ?)",
                    (1, "agent", "kiro", 7, 11, "2026-02-25 11:49:00"),
                )
                conn.execute(
                    "INSERT INTO tokens_generated VALUES (?, ?, ?, ?, ?, ?)",
                    (2, "agent", "kiro", 13, 17, "2026-02-25 12:00:00"),
                )

            self.assertEqual(
                parse_kiro_usage(db_path),
                {
                    "2026-02-25": {
                        "input_tokens": 28,
                        "output_tokens": 20,
                        "cache_read": 0,
                        "cache_write": 0,
                        "messages": 2,
                        "LOC": 0,
                    }
                },
            )

    def test_kiro_parser_filters_by_since_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "devdata.sqlite"
            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    """
                    CREATE TABLE tokens_generated (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        model TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        tokens_generated INTEGER NOT NULL,
                        tokens_prompt INTEGER NOT NULL DEFAULT 0,
                        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                conn.execute(
                    "INSERT INTO tokens_generated VALUES (?, ?, ?, ?, ?, ?)",
                    (1, "agent", "kiro", 7, 11, "2026-02-24 11:49:00"),
                )
                conn.execute(
                    "INSERT INTO tokens_generated VALUES (?, ?, ?, ?, ?, ?)",
                    (2, "agent", "kiro", 13, 17, "2026-02-25 12:00:00"),
                )

            self.assertEqual(
                parse_kiro_usage(db_path, since="2026-02-25"),
                {
                    "2026-02-25": {
                        "input_tokens": 17,
                        "output_tokens": 13,
                        "cache_read": 0,
                        "cache_write": 0,
                        "messages": 1,
                        "LOC": 0,
                    }
                },
            )

    def test_antigravity_parser_reads_usage_and_counts_user_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            write_jsonl(
                base / "brain-id" / ".system_generated" / "logs" / "transcript.jsonl",
                [
                    {
                        "created_at": "2026-05-26T07:20:11Z",
                        "type": "USER_INPUT",
                    },
                    {
                        "created_at": "2026-05-26T07:20:12Z",
                        "usage": {
                            "input_tokens": 13,
                            "output_tokens": 17,
                            "cache_read_input_tokens": 19,
                            "cache_creation_input_tokens": 23,
                        },
                    },
                ],
            )

            self.assertEqual(
                parse_antigravity_usage(base),
                {
                    "2026-05-26": {
                        "input_tokens": 13,
                        "output_tokens": 17,
                        "cache_read": 19,
                        "cache_write": 23,
                        "messages": 1,
                        "LOC": 0,
                    }
                },
            )

    def test_aggregate_and_format_output(self):
        aggregated = aggregate_stats(
            {
                "2026-04-30": {
                    "input_tokens": 1,
                    "output_tokens": 2,
                    "cache_read": 3,
                    "cache_write": 4,
                    "messages": 5,
                    "LOC": 6,
                }
            },
            {
                "2026-04-30": {
                    "input_tokens": 10,
                    "output_tokens": 20,
                    "cache_read": 30,
                    "cache_write": 40,
                    "messages": 50,
                    "LOC": 60,
                }
            },
        )

        self.assertEqual(
            format_output(aggregated),
            "\n".join(
                [
                    "+------------+-----+--------------+---------------+------------+-------------+----------+",
                    "| Date       | LOC | Input Tokens | Output Tokens | Cache Read | Cache Write | Messages |",
                    "+------------+-----+--------------+---------------+------------+-------------+----------+",
                    "| 2026-04-30 |  66 |           11 |            22 |         33 |          44 |       55 |",
                    "+------------+-----+--------------+---------------+------------+-------------+----------+",
                    "| Total      |  66 |           11 |            22 |         33 |          44 |       55 |",
                    "+------------+-----+--------------+---------------+------------+-------------+----------+",
                ]
            ),
        )

    def test_filter_last_days_keeps_calendar_window_ending_today(self):
        stats = {
            "2026-05-23": {"input_tokens": 1, "LOC": 1},
            "2026-05-24": {"input_tokens": 2, "LOC": 2},
            "2026-05-25": {"input_tokens": 3, "LOC": 3},
            "2026-05-26": {"input_tokens": 4, "LOC": 4},
        }

        self.assertEqual(
            filter_last_days(stats, 2, today="2026-05-26"),
            {
                "2026-05-25": {"input_tokens": 3, "LOC": 3},
                "2026-05-26": {"input_tokens": 4, "LOC": 4},
            },
        )

    def test_cutoff_for_days_returns_oldest_inclusive_day(self):
        self.assertEqual(cutoff_for_days(3, today="2026-05-26"), "2026-05-24")

    def test_collect_usage_accepts_provider_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            write_jsonl(
                base / "kimi" / "group" / "session" / "wire.jsonl",
                [
                    {
                        "timestamp": 1778785161.160291,
                        "message": {"type": "TurnBegin", "payload": {}},
                    }
                ],
            )

            self.assertEqual(
                collect_usage(
                    claude_path=base / "missing-claude",
                    codex_db=base / "missing.sqlite",
                    kimi_root=base / "kimi",
                    kiro_db=base / "missing-kiro.sqlite",
                    antigravity_brain=base / "missing-antigravity",
                ),
                {
                    "2026-05-15": {
                        "input_tokens": 0,
                        "output_tokens": 0,
                        "cache_read": 0,
                        "cache_write": 0,
                        "messages": 1,
                        "LOC": 0,
                    }
                },
            )

    def test_collect_usage_merges_git_loc_stats(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            loc_stats = {
                "2026-05-15": {
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cache_read": 0,
                    "cache_write": 0,
                    "messages": 0,
                    "LOC": 42,
                }
            }

            with patch("token_dashboard.parse_git_loc_usage", return_value=loc_stats):
                self.assertEqual(
                    collect_usage(
                        claude_path=base / "missing-claude",
                        codex_db=base / "missing.sqlite",
                        kimi_root=base / "missing-kimi",
                        kiro_db=base / "missing-kiro.sqlite",
                        antigravity_brain=base / "missing-antigravity",
                    ),
                    loc_stats,
                )


if __name__ == "__main__":
    unittest.main()
