#!/usr/bin/env bash
set -euo pipefail

DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/agent-orbit"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/agent-orbit"
UNIT_PATH="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/agent-orbit.service"

if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  systemctl --user disable --now agent-orbit.service 2>/dev/null || true
fi

rm -f "$UNIT_PATH"
rm -rf "$DATA_DIR"

if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  systemctl --user daemon-reload
fi

echo "Removed Orbit application and systemd unit."
if [[ "${1:-}" == "--purge-state" ]]; then
  rm -rf "$STATE_DIR"
  echo "Removed local state directory: $STATE_DIR"
else
  echo "Preserved local state directory: $STATE_DIR (pass --purge-state to remove it)"
fi
