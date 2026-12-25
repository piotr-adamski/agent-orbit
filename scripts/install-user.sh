#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/agent-orbit"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UNIT_PATH="$UNIT_DIR/agent-orbit.service"

mkdir -p "$DATA_DIR/assets" "$UNIT_DIR"
rm -rf "$DATA_DIR/__pycache__"
install -m 0644 "$REPO_ROOT"/src/agent_orbit/*.py "$DATA_DIR/"
chmod 0755 "$DATA_DIR/orbit.py"
install -m 0644 "$REPO_ROOT"/src/agent_orbit/assets/*.svg "$DATA_DIR/assets/"

sed "s|%h/.local/share/agent-orbit|$DATA_DIR|g" \
  "$REPO_ROOT/systemd/agent-orbit.service" > "$UNIT_PATH"
chmod 0644 "$UNIT_PATH"

echo "Installed Orbit into $DATA_DIR"
echo "Installed systemd user unit at $UNIT_PATH"

if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  systemctl --user daemon-reload
  if [[ "${1:-}" == "--no-enable" ]]; then
    echo "Skipped enabling service (--no-enable). Start with: systemctl --user enable --now agent-orbit.service"
  else
    systemctl --user enable --now agent-orbit.service
    echo "Enabled and started agent-orbit.service"
  fi
else
  echo "No active systemd user session detected. Enable later with:"
  echo "  systemctl --user daemon-reload && systemctl --user enable --now agent-orbit.service"
fi
