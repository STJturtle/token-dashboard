# Token Usage Dashboard

A local CLI for aggregating daily AI coding assistant usage into one table:

```text
+------------+------+--------------+---------------+------------+-------------+----------+
| Date       |  LOC | Input Tokens | Output Tokens | Cache Read | Cache Write | Messages |
+------------+------+--------------+---------------+------------+-------------+----------+
| 2026-04-30 | 2179 |        89450 |         47320 |          0 |        1820 |       15 |
+------------+------+--------------+---------------+------------+-------------+----------+
| Total      | 2179 |        89450 |         47320 |          0 |        1820 |       15 |
+------------+------+--------------+---------------+------------+-------------+----------+
```

The dashboard reads local logs from Claude Code, Codex, Kimi, Kiro, and Antigravity, then groups token usage by calendar day. It also adds a git-based `LOC` column so token usage can be compared with daily source-code churn.

## Supported Sources

| Source | Default Location |
| --- | --- |
| Claude Code | `~/.claude/projects/` |
| Codex | `~/.codex/logs_2.sqlite` |
| Kimi | `~/.kimi/sessions/` |
| Kiro | `~/Library/Application Support/Kiro/User/globalStorage/kiro.kiroagent/dev_data/devdata.sqlite` |
| Antigravity | `~/.gemini/antigravity/brain/` |

Missing or unreadable sources are skipped, so the command can still produce a partial report if you only use some assistants.

## Quick Start

Install dependencies:

```bash
python3 -m pip install -r requirements.txt
```

Run the dashboard with the default local paths:

```bash
python3 token_dashboard.py
```

Limit the report to the last 7 calendar days:

```bash
python3 token_dashboard.py --days 7
```

Export JSON instead of the formatted table:

```bash
python3 token_dashboard.py --json
```

## Options

Override any default log location:

```bash
python3 token_dashboard.py \
  --claude-path ~/.claude/projects \
  --codex-db ~/.codex/logs_2.sqlite \
  --kimi-root ~/.kimi/sessions \
  --kiro-db ~/Library/Application\ Support/Kiro/User/globalStorage/kiro.kiroagent/dev_data/devdata.sqlite \
  --antigravity-brain ~/.gemini/antigravity/brain
```

Include additional repositories in the `LOC` total:

```bash
python3 token_dashboard.py --loc-repo ~/src/project-a --loc-repo ~/src/project-b
```

Disable `LOC` aggregation:

```bash
python3 token_dashboard.py --no-loc
```

## Columns

| Column | Meaning |
| --- | --- |
| `Date` | Calendar day for the aggregated usage row. |
| `LOC` | Added plus deleted committed source-code lines for that day. Generated files, common binary assets, and non-code files are ignored. |
| `Input Tokens` | Prompt/input tokens reported by local assistant logs. |
| `Output Tokens` | Completion/output tokens reported by local assistant logs. |
| `Cache Read` | Cached input tokens read from provider cache, when available. |
| `Cache Write` | Input tokens written to provider cache, when available. |
| `Messages` | Count of assistant turns or usage records included for the day. |

## Development

Run the test suite:

```bash
python3 -m unittest
```

Project layout:

```text
token-dashboard/
├── token_dashboard.py      # CLI entry point and aggregation logic
├── parsers/                # Source-specific log parsers
├── tests/                  # Parser, LOC, and formatting tests
├── requirements.txt
└── README.md
```
