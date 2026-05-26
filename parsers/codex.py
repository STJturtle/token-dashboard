import re
import sqlite3
from pathlib import Path

from .common import (
    add_usage,
    as_regular_dict,
    daily_stats,
    day_from_timestamp,
    epoch_start_for_day,
    new_stats,
    to_int,
)


USAGE_RE = re.compile(r"codex\.turn\.token_usage\.([a-z_]+)=(\d+)")
TURN_RE = re.compile(r"turn\.id=([A-Za-z0-9_-]+)")


def _extract_usage(body):
    values = {}
    for key, value in USAGE_RE.findall(body or ""):
        values.setdefault(key, to_int(value))
    if "input_tokens" not in values and "output_tokens" not in values:
        return None

    stats = new_stats()
    stats["input_tokens"] = to_int(values.get("input_tokens"))
    stats["output_tokens"] = to_int(values.get("output_tokens"))
    stats["cache_read"] = to_int(values.get("cached_input_tokens"))
    stats["cache_write"] = 0
    return stats


def _turn_id(body):
    match = TURN_RE.search(body or "")
    return match.group(1) if match else None


def parse_codex_usage(db_path: Path, since=None):
    """Parse Codex SQLite logs for per-turn token usage."""
    db_path = Path(db_path).expanduser()
    if not db_path.exists():
        return {}

    stats = daily_stats()
    seen = set()
    try:
        with sqlite3.connect(db_path) as conn:
            where = "feedback_log_body LIKE '%codex.turn.token_usage.%'"
            params = []
            if since:
                since_ts = epoch_start_for_day(since)
                if since_ts is not None:
                    where += " AND ts >= ?"
                    params.append(since_ts)
            rows = conn.execute(
                f"""
                SELECT ts, feedback_log_body
                FROM logs
                WHERE {where}
                """,
                params,
            )
            for ts, body in rows:
                usage = _extract_usage(body)
                if not usage:
                    continue
                day = day_from_timestamp(ts)
                identity = (
                    _turn_id(body),
                    day,
                    usage["input_tokens"],
                    usage["output_tokens"],
                    usage["cache_read"],
                )
                if identity in seen:
                    continue
                seen.add(identity)
                add_usage(stats, day, usage, messages=1)
    except sqlite3.Error:
        return {}

    return as_regular_dict(stats)
