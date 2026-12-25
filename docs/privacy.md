# Privacy and security boundaries

- **No credential exports:** Orbit never reads, copies, stores, or transmits
  OAuth tokens, API keys, or cookies. It delegates queries to the already
  signed-in local CLIs.
- **No telemetry:** Orbit makes zero network requests of its own. All state
  stays on the local machine.
- **Isolated Claude `/usage` probe:** Claude Code is launched inside a private
  per-query `tmux` socket with `--safe-mode --strict-mcp-config --tools ""` and
  is never allowed to confirm trust dialogs or execute tools. The `tmux` server
  is killed in a `finally` block.
- **No conversation content:** the optional Activity tab reads only numeric
  token counters and Codex rate-limit events from local JSONL logs in RAM; it
  does not store prompts, replies, file paths, or session text.
- **Restricted local files:** Orbit sets `UMask=0077` in the systemd unit and
  writes state under `${XDG_STATE_HOME:-~/.local/state}/agent-orbit` (`0700`
  directory, `0600` files) and ephemeral tray icons under
  `$XDG_RUNTIME_DIR/agent-orbit` (`0700`).

## Data boundary summary

| Source | What Orbit reads | Stored on disk? |
| --- | --- | --- |
| `codex app-server` | Remaining `%`, window length, reset timestamp | Numeric history only (`quotas.json`, `0600`) |
| `claude /usage` (`tmux` safe mode) | Remaining `%`, window length, reset timestamp | Numeric history only (`quotas.json`, `0600`) |
| `agy usage --json` | Remaining fraction, pool name, reset timestamp | Numeric history only (`quotas.json`, `0600`) |
| Local Codex/Claude JSONL logs (Activity tab) | Timestamps and numeric token counters | RAM only; never persisted |
| Prompts, replies, API keys, OAuth tokens | Never read | Never |
