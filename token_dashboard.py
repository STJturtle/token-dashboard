# token_dashboard.py
"""
Token Usage Dashboard
=====================
This script aggregates daily token usage from Claude Code, Codex, Kimi, Kiro, and Antigravity.
It parses relevant log files and outputs a formatted table.
"""

import json
import argparse
import textwrap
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
    return coerce_positive_int(value, "--days")


def coerce_positive_int(value, label):
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{label} must be a positive integer") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError(f"{label} must be a positive integer")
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


def load_config(config_path=None):
    """Load optional config.json. Returns empty dict if missing."""
    if config_path:
        path = Path(config_path).expanduser()
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")
        with path.open() as fh:
            return json.load(fh)

    candidates = []
    candidates.append(Path.cwd() / "config.json")
    candidates.append(Path(__file__).parent / "config.json")
    for path in candidates:
        if path.exists():
            with path.open() as fh:
                return json.load(fh)
    return {}


def write_json_report(output_dir, member, data):
    out = Path(output_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    dest = out / f"{member}.json"
    with dest.open("w") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    return dest


def write_html_report(output_dir, member, data):
    out = Path(output_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    dest = out / f"{member}.html"
    headers = ["Date", "LOC", "Input Tokens", "Output Tokens", "Cache Read", "Cache Write", "Messages"]
    totals = {k: 0 for k in ("LOC", "input_tokens", "output_tokens", "cache_read", "cache_write", "messages")}
    rows = []
    for day in sorted(data.keys()):
        s = data[day]
        for k in totals:
            totals[k] += s.get(k, 0)
        rows.append([
            day,
            s.get("LOC", 0),
            s.get("input_tokens", 0),
            s.get("output_tokens", 0),
            s.get("cache_read", 0),
            s.get("cache_write", 0),
            s.get("messages", 0),
        ])
    rows.append(["Total", totals["LOC"], totals["input_tokens"], totals["output_tokens"],
                 totals["cache_read"], totals["cache_write"], totals["messages"]])

    def td(val, is_date=False):
        align = "left" if is_date else "right"
        return f'<td style="padding:6px 12px;text-align:{align}">{val}</td>'

    header_html = "".join(f"<th style='padding:6px 12px;background:#1a1a2e;color:#e0e0e0'>{h}</th>" for h in headers)
    body_rows = []
    for i, row in enumerate(rows[:-1]):
        bg = "#16213e" if i % 2 == 0 else "#0f3460"
        cells = td(row[0], is_date=True) + "".join(td(f"{v:,}") for v in row[1:])
        body_rows.append(f'<tr style="background:{bg};color:#e0e0e0">{cells}</tr>')
    total = rows[-1]
    total_cells = td(total[0], is_date=True) + "".join(td(f"{v:,}") for v in total[1:])
    body_rows.append(f'<tr style="background:#533483;color:#fff;font-weight:bold">{total_cells}</tr>')

    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    html = textwrap.dedent(f"""\
        <!DOCTYPE html>
        <html lang="en">
        <head>
          <meta charset="utf-8">
          <title>Token Dashboard — {member}</title>
          <style>body{{font-family:monospace;background:#0a0a0a;margin:2rem}}
          table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #333}}</style>
        </head>
        <body>
          <h2 style="color:#e0e0e0">Token Dashboard — {member}</h2>
          <p style="color:#888">Generated {generated}</p>
          <table>
            <thead><tr>{header_html}</tr></thead>
            <tbody>{''.join(body_rows)}</tbody>
          </table>
        </body>
        </html>
    """)
    with dest.open("w") as fh:
        fh.write(html)
    return dest


def build_arg_parser():
    home = Path.home()
    parser = argparse.ArgumentParser(description="Aggregate daily AI coding assistant token usage.")
    parser.add_argument("--config", help="Path to config.json (default: config.json next to script).")
    parser.add_argument("--member", help="Member name used for output file names.")
    parser.add_argument("--output-dir", help="Directory to write <member>.json and <member>.html.")
    parser.add_argument("--no-html", action="store_true", help="Skip HTML report when --output-dir is set.")
    parser.add_argument("--claude-path", default=None)
    parser.add_argument("--codex-db", default=None)
    parser.add_argument("--kimi-root", default=None)
    parser.add_argument("--kiro-db", default=None)
    parser.add_argument("--antigravity-brain", default=None)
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


def _resolve_paths(args, cfg):
    """Merge CLI args over config, then fall back to default paths."""
    home = Path.home()
    log_paths = cfg.get("log_paths", {})

    def pick(cli_val, cfg_key, default):
        if cli_val is not None:
            return Path(cli_val).expanduser()
        raw = log_paths.get(cfg_key)
        if raw:
            return Path(raw).expanduser()
        return Path(default).expanduser()

    return {
        "claude_path": pick(args.claude_path, "claude_path", home / ".claude" / "projects"),
        "codex_db": pick(args.codex_db, "codex_db", home / ".codex" / "logs_2.sqlite"),
        "kimi_root": pick(args.kimi_root, "kimi_root", home / ".kimi" / "sessions"),
        "kiro_db": pick(
            args.kiro_db,
            "kiro_db",
            home / "Library" / "Application Support" / "Kiro" / "User"
            / "globalStorage" / "kiro.kiroagent" / "dev_data" / "devdata.sqlite",
        ),
        "antigravity_brain": pick(
            args.antigravity_brain, "antigravity_brain", home / ".gemini" / "antigravity" / "brain"
        ),
    }


def main(argv=None):
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    cfg = load_config(args.config)

    days = args.days
    if days is None and cfg.get("days") is not None:
        days = coerce_positive_int(cfg.get("days"), "days")
    member = args.member or cfg.get("member")
    output_dir = args.output_dir or cfg.get("output_dir")
    write_html = not args.no_html and cfg.get("html", True)

    since = cutoff_for_days(days)
    paths = _resolve_paths(args, cfg)

    aggregated = collect_usage(
        claude_path=paths["claude_path"],
        codex_db=paths["codex_db"],
        kimi_root=paths["kimi_root"],
        kiro_db=paths["kiro_db"],
        antigravity_brain=paths["antigravity_brain"],
        include_loc=not args.no_loc,
        loc_repos=[Path(repo).expanduser() for repo in args.loc_repo],
        since=since,
    )
    aggregated = filter_last_days(aggregated, days)

    if args.json:
        print(json.dumps(aggregated, indent=2, sort_keys=True))
    else:
        print(format_output(aggregated))

    if output_dir and member:
        json_path = write_json_report(output_dir, member, aggregated)
        print(f"JSON report: {json_path}")
        if write_html:
            html_path = write_html_report(output_dir, member, aggregated)
            print(f"HTML report: {html_path}")

if __name__ == "__main__":
    main()
