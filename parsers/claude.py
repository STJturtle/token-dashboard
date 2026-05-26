# parsers/claude.py
"""
Parser for Claude Code token usage logs.
The logs are stored in JSONL files under ~/.claude/projects/.
Each line may contain fields such as 'timestamp', 'input_tokens', 'output_tokens', 'cache_read', 'cache_write', 'messages'.
The parser extracts daily aggregates.
"""

from pathlib import Path
import re
import sqlite3

from .common import (
    add_usage,
    as_regular_dict,
    daily_stats,
    day_from_timestamp,
    new_stats,
    parse_json_line,
    to_int,
    usage_from_mapping,
)

TIMESTAMP_DAY_RE = re.compile(r'"(?:timestamp|time)"\s*:\s*"(\d{4}-\d{2}-\d{2})')


def _usage_payload(record):
    message = record.get("message")
    if isinstance(message, dict):
        usage = message.get("usage")
        if isinstance(usage, dict):
            return usage
    usage = record.get("usage")
    if isinstance(usage, dict):
        return usage
    return None


def _line_day(line):
    match = TIMESTAMP_DAY_RE.search(line)
    return match.group(1) if match else None


def parse_claude_usage(base_path: Path, since=None):
    """Parse Claude Code JSONL logs into daily token totals."""
    daily = daily_stats()
    base_path = Path(base_path).expanduser()
    if base_path.exists():
        for jsonl_file in base_path.rglob("*.jsonl"):
            try:
                with jsonl_file.open("r", encoding="utf-8") as f:
                    for line in f:
                        if '"usage"' not in line:
                            continue
                        if since:
                            fast_day = _line_day(line)
                            if fast_day and fast_day < since:
                                continue
                        data = parse_json_line(line)
                        if not isinstance(data, dict):
                            continue
                        usage = _usage_payload(data)
                        if not usage:
                            continue
                        day = day_from_timestamp(data.get("timestamp") or data.get("time"))
                        if since and day and day < since:
                            continue
                        add_usage(daily, day, usage_from_mapping(usage), messages=1)
            except OSError:
                # ignore unreadable files
                continue
    _add_dashboard_db_fallback(daily, base_path.parent / "token-dashboard.db", since=since)
    return as_regular_dict(daily)


def _add_dashboard_db_fallback(daily, db_path, since=None):
    """Fill historical Claude days from token-dashboard.db when JSONL has no day."""
    db_path = Path(db_path).expanduser()
    if not db_path.exists():
        return

    try:
        with sqlite3.connect(db_path) as conn:
            where = """
                input_tokens + output_tokens + cache_read_tokens
                    + cache_create_5m_tokens + cache_create_1h_tokens > 0
            """
            params = []
            if since:
                where += " AND substr(timestamp, 1, 10) >= ?"
                params.append(since)
            rows = conn.execute(
                f"""
                SELECT
                    substr(timestamp, 1, 10) AS day,
                    sum(input_tokens),
                    sum(output_tokens),
                    sum(cache_read_tokens),
                    sum(cache_create_5m_tokens + cache_create_1h_tokens),
                    count(*)
                FROM messages
                WHERE {where}
                GROUP BY day
                """,
                params,
            )
            for day, input_tokens, output_tokens, cache_read, cache_write, messages in rows:
                if day in daily:
                    continue
                usage = new_stats()
                usage["input_tokens"] = to_int(input_tokens)
                usage["output_tokens"] = to_int(output_tokens)
                usage["cache_read"] = to_int(cache_read)
                usage["cache_write"] = to_int(cache_write)
                add_usage(daily, day, usage, messages=to_int(messages))
    except sqlite3.Error:
        return
