from pathlib import Path

from .common import (
    add_usage,
    as_regular_dict,
    daily_stats,
    day_from_timestamp,
    parse_json_line,
    usage_from_mapping,
)


def _record_day(record):
    return day_from_timestamp(
        record.get("created_at")
        or record.get("timestamp")
        or record.get("completed_at")
        or record.get("started_at")
    )


def _usage_payload(record):
    usage = record.get("usage")
    if isinstance(usage, dict):
        return usage
    content = record.get("content")
    if isinstance(content, dict):
        usage = content.get("usage")
        if isinstance(usage, dict):
            return usage
    return None


def parse_antigravity_usage(brain_root: Path, since=None):
    """Parse Antigravity transcript.jsonl files under the brain directory."""
    brain_root = Path(brain_root).expanduser()
    if not brain_root.exists():
        return {}

    stats = daily_stats()
    for jsonl_file in brain_root.rglob("transcript.jsonl"):
        if ".system_generated/logs" not in jsonl_file.as_posix():
            continue
        try:
            with jsonl_file.open("r", encoding="utf-8") as handle:
                for line in handle:
                    record = parse_json_line(line)
                    if not isinstance(record, dict):
                        continue
                    day = _record_day(record)
                    if since and day and day < since:
                        continue
                    if record.get("type") == "USER_INPUT":
                        add_usage(stats, day, {}, messages=1)
                    usage = _usage_payload(record)
                    if usage:
                        add_usage(stats, day, usage_from_mapping(usage))
        except OSError:
            continue

    return as_regular_dict(stats)
