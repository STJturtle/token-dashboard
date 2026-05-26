import json
from collections import defaultdict
from datetime import datetime


STAT_KEYS = ("input_tokens", "output_tokens", "cache_read", "cache_write", "messages", "LOC")


def new_stats():
    return {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read": 0,
        "cache_write": 0,
        "messages": 0,
        "LOC": 0,
    }


def daily_stats():
    return defaultdict(new_stats)


def to_int(value):
    if value is None:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def parse_json_line(line):
    try:
        return json.loads(line)
    except json.JSONDecodeError:
        return None


def day_from_timestamp(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value).date().isoformat()
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            return datetime.fromisoformat(text).astimezone().date().isoformat()
        except ValueError:
            pass
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, fmt).date().isoformat()
            except ValueError:
                continue
    return None


def epoch_start_for_day(day):
    if not day:
        return None
    try:
        return int(datetime.strptime(day, "%Y-%m-%d").timestamp())
    except (TypeError, ValueError):
        return None


def first_present(mapping, *keys):
    for key in keys:
        if key in mapping:
            return mapping[key]
    return 0


def usage_from_mapping(mapping):
    if not isinstance(mapping, dict):
        return new_stats()

    cache_creation = mapping.get("cache_creation")
    if isinstance(cache_creation, dict):
        nested_cache_write = (
            to_int(cache_creation.get("ephemeral_5m_input_tokens"))
            + to_int(cache_creation.get("ephemeral_1h_input_tokens"))
        )
    else:
        nested_cache_write = 0

    cache_write = first_present(
        mapping,
        "cache_write",
        "cache_write_tokens",
        "cache_creation_input_tokens",
        "cacheCreationInputTokens",
    )
    if cache_write == 0:
        cache_write = nested_cache_write

    stats = new_stats()
    stats["input_tokens"] = to_int(
        first_present(
            mapping,
            "input_tokens",
            "prompt_tokens",
            "inputTokens",
            "promptTokens",
        )
    )
    stats["output_tokens"] = to_int(
        first_present(
            mapping,
            "output_tokens",
            "completion_tokens",
            "outputTokens",
            "completionTokens",
        )
    )
    stats["cache_read"] = to_int(
        first_present(
            mapping,
            "cache_read",
            "cache_read_tokens",
            "cache_read_input_tokens",
            "cached_input_tokens",
            "cacheReadInputTokens",
        )
    )
    stats["cache_write"] = to_int(cache_write)
    stats["LOC"] = to_int(first_present(mapping, "LOC", "loc", "lines_of_code"))
    return stats


def add_usage(day_stats, day, usage, messages=0):
    if day is None:
        return
    for key in ("input_tokens", "output_tokens", "cache_read", "cache_write", "LOC"):
        day_stats[day][key] += to_int(usage.get(key))
    day_stats[day]["messages"] += messages


def as_regular_dict(stats):
    return {day: dict(values) for day, values in stats.items()}
