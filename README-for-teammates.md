# Token Dashboard — Teammate Install Guide

Tracks daily AI coding-assistant token usage (Claude, Codex, Kimi, Kiro, Antigravity).
Runs locally. Nothing is sent anywhere. Reports land in a folder you choose.

## Requirements

- macOS
- Python 3 (`python3 --version` to check; install from python.org if missing)

## Install

1. Unzip the release bundle and open a terminal in that folder.
2. Run:
   ```bash
   chmod +x manage.sh
   ./manage.sh install
   ```

That's it. The installer auto-detects your macOS username and writes `~/token-dashboard/config.json` with sensible defaults. Reports land in `~/token-reports/`.

## Run Manually

```bash
dashboard
```

Extra flags work normally:

```bash
dashboard --days 14
dashboard --json
```

Reports are written to your `output_dir`:
- `<output_dir>/<member>.json`
- `<output_dir>/<member>.html`  (open in any browser)

## Scheduled Run

The installer sets up a macOS LaunchAgent that runs automatically every **Friday at 5:00 PM**.

Logs are at `~/Library/Logs/token-dashboard/`.

To check status:
```bash
launchctl list | grep token-dashboard
```

## Troubleshooting

**No data shown** — Check that the log path exists. Kiro/Kimi/Codex are skipped silently if the DB is absent.

**LaunchAgent not firing** — Verify config.json exists and `member`/`output_dir` are set. Check error log:
```bash
cat ~/Library/Logs/token-dashboard/token-dashboard-error.log
```
