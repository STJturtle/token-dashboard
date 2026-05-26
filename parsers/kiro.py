import sqlite3
from pathlib import Path

from .common import add_usage, as_regular_dict, daily_stats, day_from_timestamp, new_stats, to_int


def _usage_from_row(tokens_generated, tokens_prompt):
    stats = new_stats()
    stats["input_tokens"] = to_int(tokens_prompt)
    stats["output_tokens"] = to_int(tokens_generated)
    return stats


def parse_kiro_usage(db_path: Path, since=None):
    """Parse Kiro dev_data SQLite token totals."""
    db_path = Path(db_path).expanduser()
    if not db_path.exists():
        return {}

    stats = daily_stats()
    try:
        with sqlite3.connect(db_path) as conn:
            where = ""
            params = []
            if since:
                where = "WHERE date(timestamp) >= ?"
                params.append(since)
            rows = conn.execute(
                f"""
                SELECT timestamp, tokens_generated, tokens_prompt
                FROM tokens_generated
                {where}
                """,
                params,
            )
            for timestamp, tokens_generated, tokens_prompt in rows:
                day = day_from_timestamp(timestamp)
                usage = _usage_from_row(tokens_generated, tokens_prompt)
                add_usage(stats, day, usage, messages=1)
    except sqlite3.Error:
        return {}

    return as_regular_dict(stats)
