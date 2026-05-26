# token_dashboard.py
"""
Token Usage Dashboard
=====================
This script aggregates daily token usage from Claude Code, Codex, Kimi, Kiro, and Antigravity.
It parses relevant log files and outputs a formatted table.
"""

import json
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

from parsers.antigravity import parse_antigravity_usage
from parsers.claude import parse_claude_usage
from parsers.codex import parse_codex_usage
from parsers.kiro import parse_kiro_usage
from parsers.kimi import parse_kimi_usage
from parsers.loc import parse_git_loc_usage

def aggregate_stats(*dicts):
    """Combine multiple date->stats dictionaries into aggregated results.
    """
    aggregated = {}
    for d in dicts:
        for day, data in d.items():
            if day not in aggregated:
                aggregated[day] = data.copy()
            else:
                for k, v in data.items():
                    aggregated[day][k] = aggregated[day].get(k, 0) + v
    return aggregated


def collect_usage(
    claude_path,
    codex_db,
    kimi_root,
    kiro_db,
    antigravity_brain,
    include_loc=True,
    loc_repos=None,
    since=None,
):
    """Parse all configured providers and return aggregated daily stats."""
    provider_jobs = {
        "claude": lambda: parse_claude_usage(Path(claude_path), since=since),
        "codex": lambda: parse_codex_usage(Path(codex_db), since=since),
        "kimi": lambda: parse_kimi_usage(Path(kimi_root), since=since),
        "kiro": lambda: parse_kiro_usage(Path(kiro_db), since=since),
        "antigravity": lambda: parse_antigravity_usage(Path(antigravity_brain), since=since),
    }

    with ThreadPoolExecutor(max_workers=len(provider_jobs) + 1) as executor:
        provider_futures = {
            name: executor.submit(job)
            for name, job in provider_jobs.items()
        }
        loc_future = None
        if include_loc and since:
            loc_future = executor.submit(
                parse_git_loc_usage,
                claude_path=Path(claude_path),
                codex_db=Path(codex_db),
                extra_paths=loc_repos,
                since=since,
            )

        claude_stats = provider_futures["claude"].result()
        codex_stats = provider_futures["codex"].result()
        kimi_stats = provider_futures["kimi"].result()
        kiro_stats = provider_futures["kiro"].result()
        antigravity_stats = provider_futures["antigravity"].result()

    token_stats = aggregate_stats(
        claude_stats,
        codex_stats,
        kimi_stats,
        kiro_stats,
        antigravity_stats,
    )
    if not include_loc:
        return token_stats

    first_token_day = min(token_stats.keys()) if token_stats else None
    loc_since = since or first_token_day
    if since:
        loc_stats = loc_future.result() if loc_future else {}
    else:
        loc_stats = parse_git_loc_usage(
            claude_path=Path(claude_path),
            codex_db=Path(codex_db),
            extra_paths=loc_repos,
            since=loc_since,
        )
    return aggregate_stats(token_stats, loc_stats)


def positive_int(value):
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--days must be a positive integer") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError("--days must be a positive integer")
    return parsed


def cutoff_for_days(days, today=None):
    """Return the oldest inclusive day for a last-N-days report."""
    if days is None:
        return None
    if today is None:
        today_date = date.today()
    elif isinstance(today, date):
        today_date = today
    else:
        today_date = datetime.strptime(str(today), "%Y-%m-%d").date()
    return (today_date - timedelta(days=days - 1)).isoformat()


def filter_last_days(stats, days, today=None):
    """Return rows whose date is inside the last N calendar days."""
    if days is None:
        return stats
    if today is None:
        today_date = date.today()
    elif isinstance(today, date):
        today_date = today
    else:
        today_date = datetime.strptime(str(today), "%Y-%m-%d").date()

    cutoff = datetime.strptime(cutoff_for_days(days, today=today_date), "%Y-%m-%d").date()
    filtered = {}
    for day, values in stats.items():
        try:
            row_date = datetime.strptime(day, "%Y-%m-%d").date()
        except ValueError:
            continue
        if cutoff <= row_date <= today_date:
            filtered[day] = values
    return filtered


def format_output(agg_stats):
    """Format aggregated stats into the required table string.
    """
    headers = ["Date", "LOC", "Input Tokens", "Output Tokens", "Cache Read", "Cache Write", "Messages"]
    rows = []
    totals = {
        "LOC": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read": 0,
        "cache_write": 0,
        "messages": 0,
    }
    for day in sorted(agg_stats.keys()):
        s = agg_stats[day]
        for key in totals:
            totals[key] += s.get(key, 0)
        rows.append(
            [
                day,
                str(s.get("LOC", 0)),
                str(s.get("input_tokens", 0)),
                str(s.get("output_tokens", 0)),
                str(s.get("cache_read", 0)),
                str(s.get("cache_write", 0)),
                str(s.get("messages", 0)),
            ]
        )
    rows.append(
        [
            "Total",
            str(totals["LOC"]),
            str(totals["input_tokens"]),
            str(totals["output_tokens"]),
            str(totals["cache_read"]),
            str(totals["cache_write"]),
            str(totals["messages"]),
        ]
    )

    widths = [
        max(len(header), *(len(row[index]) for row in rows)) if rows else len(header)
        for index, header in enumerate(headers)
    ]

    def separator():
        return "+" + "+".join("-" * (width + 2) for width in widths) + "+"

    def format_row(values):
        cells = []
        for index, value in enumerate(values):
            if index == 0:
                cells.append(f" {value:<{widths[index]}} ")
            else:
                cells.append(f" {value:>{widths[index]}} ")
        return "|" + "|".join(cells) + "|"

    lines = [separator(), format_row(headers), separator()]
    daily_rows = rows[:-1]
    total_row = rows[-1]
    lines.extend(format_row(row) for row in daily_rows)
    if daily_rows:
        lines.append(separator())
    lines.append(format_row(total_row))
    lines.append(separator())
    return "\n".join(lines)


def build_arg_parser():
    home = Path.home()
    parser = argparse.ArgumentParser(description="Aggregate daily AI coding assistant token usage.")
    parser.add_argument("--claude-path", default=home / ".claude" / "projects")
    parser.add_argument("--codex-db", default=home / ".codex" / "logs_2.sqlite")
    parser.add_argument("--kimi-root", default=home / ".kimi" / "sessions")
    parser.add_argument(
        "--kiro-db",
        default=home
        / "Library"
        / "Application Support"
        / "Kiro"
        / "User"
        / "globalStorage"
        / "kiro.kiroagent"
        / "dev_data"
        / "devdata.sqlite",
    )
    parser.add_argument(
        "--antigravity-brain",
        default=home / ".gemini" / "antigravity" / "brain",
    )
    parser.add_argument(
        "--loc-repo",
        action="append",
        default=[],
        help="Extra git repository or working directory to include for LOC.",
    )
    parser.add_argument(
        "--no-loc",
        action="store_true",
        help="Disable git-based LOC aggregation.",
    )
    parser.add_argument(
        "--days",
        type=positive_int,
        help="Show only the last N calendar days, ending today.",
    )
    parser.add_argument("--json", action="store_true", help="Output aggregated stats as JSON.")
    return parser


def main(argv=None):
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    since = cutoff_for_days(args.days)

    aggregated = collect_usage(
        claude_path=Path(args.claude_path).expanduser(),
        codex_db=Path(args.codex_db).expanduser(),
        kimi_root=Path(args.kimi_root).expanduser(),
        kiro_db=Path(args.kiro_db).expanduser(),
        antigravity_brain=Path(args.antigravity_brain).expanduser(),
        include_loc=not args.no_loc,
        loc_repos=[Path(repo).expanduser() for repo in args.loc_repo],
        since=since,
    )
    aggregated = filter_last_days(aggregated, args.days)
    if args.json:
        print(json.dumps(aggregated, indent=2, sort_keys=True))
    else:
        print(format_output(aggregated))

if __name__ == "__main__":
    main()
