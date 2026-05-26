#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="$HOME/token-dashboard"
PLIST_LABEL="com.token-dashboard.publish"
PLIST_PATH="$HOME/Library/LaunchAgents/${PLIST_LABEL}.plist"
LOG_DIR="$HOME/Library/Logs/token-dashboard"

usage() {
  echo "Usage: ./manage.sh <command> [args]"
  echo ""
  echo "Commands:"
  echo "  install          Install dashboard, create LaunchAgent (runs every Friday 17:00)"
  echo "  release [VER]    Build distributable zip (default version: YYYYMMDD)"
  exit 1
}

cmd_install() {
  MEMBER="${USER:-$(whoami)}"

  echo "==> Checking Python 3..."
  if ! command -v python3 &>/dev/null; then
    echo "ERROR: python3 not found. Install Python 3 from https://www.python.org/downloads/" >&2
    exit 1
  fi
  echo "    Found: $(python3 --version)"

  echo "==> Installing to $INSTALL_DIR..."
  mkdir -p "$INSTALL_DIR"
  cp -R "$SCRIPT_DIR/parsers" "$INSTALL_DIR/"
  cp "$SCRIPT_DIR/token_dashboard.py" "$INSTALL_DIR/"

  echo "==> Writing config.json (member=$MEMBER)..."
  cat > "$INSTALL_DIR/config.json" <<JSON
{
  "member": "${MEMBER}",
  "days": 7,
  "output_dir": "~/token-reports",
  "html": true,
  "log_paths": {
    "claude_path": "~/.claude/projects",
    "codex_db": "~/.codex/logs_2.sqlite",
    "kimi_root": "~/.kimi/sessions",
    "kiro_db": "~/Library/Application Support/Kiro/User/globalStorage/kiro.kiroagent/dev_data/devdata.sqlite",
    "antigravity_brain": "~/.gemini/antigravity/brain"
  }
}
JSON

  echo "==> Creating wrapper command 'dashboard'..."
  cat > "$INSTALL_DIR/dashboard" <<'WRAPPER'
#!/usr/bin/env bash
DIR="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$DIR/token_dashboard.py" --config "$DIR/config.json" "$@"
WRAPPER
  chmod +x "$INSTALL_DIR/dashboard"

  BIN_DIR="/usr/local/bin"
  if [[ -w "$BIN_DIR" ]]; then
    ln -sf "$INSTALL_DIR/dashboard" "$BIN_DIR/dashboard"
    echo "    Linked: dashboard -> $BIN_DIR/dashboard"
  else
    mkdir -p "$HOME/.local/bin"
    ln -sf "$INSTALL_DIR/dashboard" "$HOME/.local/bin/dashboard"
    SHELL_RC="$HOME/.zprofile"
    if ! grep -q '/.local/bin' "$SHELL_RC" 2>/dev/null; then
      echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$SHELL_RC"
    fi
    echo "    Linked: dashboard -> ~/.local/bin/dashboard (added to PATH in ~/.zprofile)"
    echo "    Run: source ~/.zprofile  (or open a new terminal)"
  fi

  echo "==> Creating log directory $LOG_DIR..."
  mkdir -p "$LOG_DIR"

  echo "==> Installing LaunchAgent (Friday 17:00 local time)..."
  local PYTHON3_PATH
  PYTHON3_PATH="$(command -v python3)"
  cat > "$PLIST_PATH" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${PLIST_LABEL}</string>

  <key>ProgramArguments</key>
  <array>
    <string>${PYTHON3_PATH}</string>
    <string>${INSTALL_DIR}/token_dashboard.py</string>
    <string>--config</string>
    <string>${INSTALL_DIR}/config.json</string>
  </array>

  <key>WorkingDirectory</key>
  <string>${INSTALL_DIR}</string>

  <key>StartCalendarInterval</key>
  <dict>
    <key>Weekday</key>
    <integer>5</integer>
    <key>Hour</key>
    <integer>17</integer>
    <key>Minute</key>
    <integer>0</integer>
  </dict>

  <key>StandardOutPath</key>
  <string>${LOG_DIR}/token-dashboard.log</string>
  <key>StandardErrorPath</key>
  <string>${LOG_DIR}/token-dashboard-error.log</string>

  <key>RunAtLoad</key>
  <false/>
</dict>
</plist>
PLIST

  launchctl unload "$PLIST_PATH" 2>/dev/null || true
  launchctl load "$PLIST_PATH"
  echo "    LaunchAgent loaded."

  echo ""
  echo "Done. Token dashboard installed at $INSTALL_DIR"
  echo ""
  echo "Run manually:  dashboard"
  echo "Extra flags:   dashboard --days 14  |  dashboard --json"
  echo "Scheduled:     every Friday at 17:00"
  echo "Reports:       ~/token-reports/${MEMBER}.json  and  ~/token-reports/${MEMBER}.html"
  echo "Logs:          $LOG_DIR"
}

cmd_release() {
  local VERSION="${1:-$(date +%Y%m%d)}"
  local BUNDLE_NAME="token-dashboard-${VERSION}"
  local DIST_DIR="$SCRIPT_DIR/dist"
  local STAGE="${DIST_DIR}/${BUNDLE_NAME}"

  echo "==> Staging release $BUNDLE_NAME..."
  rm -rf "$STAGE"
  mkdir -p "$STAGE"

  cp "$SCRIPT_DIR/token_dashboard.py" "$STAGE/"
  cp "$SCRIPT_DIR/manage.sh" "$STAGE/"
  cp "$SCRIPT_DIR/README-for-teammates.md" "$STAGE/"
  chmod +x "$STAGE/manage.sh"

  cp -R "$SCRIPT_DIR/parsers" "$STAGE/"
  find "$STAGE" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
  find "$STAGE" -name "*.pyc" -delete 2>/dev/null || true

  echo "==> Creating archive..."
  cd "$DIST_DIR"
  rm -f "${BUNDLE_NAME}.zip"
  zip -r "${BUNDLE_NAME}.zip" "$BUNDLE_NAME"
  echo ""
  echo "Release: $DIST_DIR/${BUNDLE_NAME}.zip"
  echo "Contents:"
  unzip -l "$DIST_DIR/${BUNDLE_NAME}.zip"
}

case "${1:-}" in
  install)   cmd_install ;;
  release)   cmd_release "${2:-}" ;;
  *)         usage ;;
esac
