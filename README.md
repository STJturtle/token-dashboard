# Token Usage Dashboard

## Overview
This project aggregates daily token usage from AI coding assistants:
- Claude Code
- Codex
- Kimi
- Kiro
- Antigravity (Gemini)

The goal is to produce a table in the following format:
```
Date
LOC
Input Tokens
Output Tokens
Cache Read
Cache Write
Messages
2026-04-30
2179
89450
47320
0
1820
15
```

## Current Progress
- Identified log locations for each service:
  - Claude Code: `~/.claude/projects/`
  - Codex: `~/.codex/...` (uses SQLite DB)
  - Kimi: `~/.kimi/sessions/*/wire.jsonl`
  - Kiro: `~/Library/Application Support/Kiro/User/globalStorage/kiro.kiroagent/dev_data/devdata.sqlite`
  - Antigravity: transcript files under `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl`
- Explored the `ccusage` tool, which works for Claude and Codex but not for Kimi/Antigravity.
- Implemented a custom Python CLI that parses local logs and aggregates daily usage.

## Usage

Run with the default local paths:

```bash
python3 token_dashboard.py
```

Output is a tab-separated table:

```text
+------------+------+--------------+---------------+------------+-------------+----------+
| Date       |  LOC | Input Tokens | Output Tokens | Cache Read | Cache Write | Messages |
+------------+------+--------------+---------------+------------+-------------+----------+
| 2026-04-30 | 2179 |        89450 |         47320 |          0 |        1820 |       15 |
+------------+------+--------------+---------------+------------+-------------+----------+
```

JSON output is also available:

```bash
python3 token_dashboard.py --json
```

Limit the report to the last N calendar days:

```bash
python3 token_dashboard.py --days=7
```

Default paths can be overridden:

```bash
python3 token_dashboard.py \
  --claude-path ~/.claude/projects \
  --codex-db ~/.codex/logs_2.sqlite \
  --kimi-root ~/.kimi/sessions \
  --kiro-db ~/Library/Application\ Support/Kiro/User/globalStorage/kiro.kiroagent/dev_data/devdata.sqlite \
  --antigravity-brain ~/.gemini/antigravity/brain
```

The `LOC` column is git-based. The CLI discovers repositories from Claude/Codex
working-directory metadata, then counts committed source-code churn by day as
added plus deleted lines. Extra repositories can be included with `--loc-repo`;
LOC aggregation can be disabled with `--no-loc`.

## Next Steps
1. Add more real-world fixture cases as log formats evolve.
2. Add Kiro/Warp parsers if their local logs expose stable token metadata.
3. Optional: web UI with charts and provider filters.

## Directory Structure (planned)
```
token-dashboard/
├─ README.md               # This file
├─ token_dashboard.py      # Main CLI script
├─ parsers/
│   ├─ __init__.py
│   ├─ claude.py
│   ├─ codex.py
│   ├─ kimi.py
│   └─ antigravity.py
├─ tests/
│   └─ test_parsers.py
└─ requirements.txt        # Python dependencies
```
