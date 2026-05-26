from pathlib import Path

from .common import (
    add_usage,
    as_regular_dict,
    daily_stats,
    day_from_timestamp,
    parse_json_line,
    usage_from_mapping,
)


def _usage_payload(record):
    message = record.get("message")
    if isinstance(message, dict):
        payload = message.get("payload")
        if isinstance(payload, dict):
            usage = payload.get("usage")
            if isinstance(usage, dict):
                return usage
            if message.get("type") == "Usage":
                return payload
    usage = record.get("usage")
    if isinstance(usage, dict):
        return usage
    return None


def parse_kimi_usage(sessions_root: Path, since=None):
    """Parse Kimi wire.jsonl session logs."""
    sessions_root = Path(sessions_root).expanduser()
    if not sessions_root.exists():
        return {}

    stats = daily_stats()
    for jsonl_file in sessions_root.rglob("wire.jsonl"):
        try:
            with jsonl_file.open("r", encoding="utf-8") as handle:
                for line in handle:
                    record = parse_json_line(line)
                    if not isinstance(record, dict):
                        continue
                    day = day_from_timestamp(record.get("timestamp"))
                    if since and day and day < since:
                        continue
                    message = record.get("message")
                    if isinstance(message, dict) and message.get("type") == "TurnBegin":
                        add_usage(stats, day, {}, messages=1)
                    usage = _usage_payload(record)
                    if usage:
                        add_usage(stats, day, usage_from_mapping(usage))
        except OSError:
            continue

    return as_regular_dict(stats)
