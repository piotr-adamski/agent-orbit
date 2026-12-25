# Configuration

Orbit requires no config file and runs with sensible defaults out of the box.
Optional customization uses environment variables, custom icon files, and UI
layout preferences.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `ORBIT_LANG` | auto (`LC_ALL`/`LC_MESSAGES`/`LANG`, fallback `en`) | Force UI language (`en` or `pl`) |
| `ORBIT_CODEX_BIN` | `PATH`, `~/.local/bin`, `/usr/local/bin`, `/usr/bin` | Override path to `codex` binary |
| `ORBIT_CLAUDE_BIN` | `PATH`, `~/.local/bin`, `/usr/local/bin`, `/usr/bin` | Override path to `claude` binary |
| `ORBIT_AGY_BIN` | `PATH`, `~/.local/bin`, `/usr/local/bin`, `/usr/bin` | Override path to `agy` binary |
| `ORBIT_TMUX_BIN` | `PATH`, `~/.local/bin`, `/usr/local/bin`, `/usr/bin` | Override path to `tmux` binary |
| `ORBIT_CLAUDE_CWD` | `$HOME` | Working directory for the isolated Claude `/usage` probe |
| `XDG_DATA_HOME` | `~/.local/share` | Installation base directory (`$XDG_DATA_HOME/agent-orbit`) |
| `XDG_CONFIG_HOME` | `~/.config` | Optional custom icons directory |
| `XDG_STATE_HOME` | `~/.local/state` | State directory for `quotas.json` and `layout.json` |

### Setting overrides for the systemd user service

```bash
systemctl --user edit agent-orbit.service
```

Add an `[Service]` override block, then restart:

```ini
[Service]
Environment=ORBIT_LANG=en
Environment=ORBIT_CODEX_BIN=/custom/path/to/codex
Environment=ORBIT_CLAUDE_CWD=/path/to/trusted-directory
```

```bash
systemctl --user restart agent-orbit.service
```

## Custom icons

Orbit ships original Apache-2.0 SVG icons under `src/agent_orbit/assets/`. To
override any provider icon locally without modifying the repo, place a file
named `codex`, `claude`, or `antigravity` with `.svg` or `.png` extension in:

```text
${XDG_CONFIG_HOME:-~/.config}/agent-orbit/icons/
```

`.svg` is preferred over `.png` if both exist.

## Keyboard shortcuts and layout

- **`Esc`:** cancel active card drag, or hide the window to the tray.
- **`Ctrl+M`:** hide the window to the tray.
- **`Ctrl+R`:** trigger an immediate quota refresh for all CLIs.
- **Drag card header:** reorder provider cards directly in the panel.
- **Grid button (top right):** switch between `Vertical` (1 column),
  `2 columns`, and `Horizontal` (3 columns), or reorder tiles with buttons.

Layout preferences are saved automatically to
`${XDG_STATE_HOME:-~/.local/state}/agent-orbit/layout.json`.

## Local state files and D-Bus interface

- **`${XDG_STATE_HOME:-~/.local/state}/agent-orbit/quotas.json`** (`0600` in
  `0700` dir): rolling 21-day history of numeric percentage and reset-timestamp
  samples per provider. No tokens or conversation text are stored.
- **`${XDG_STATE_HOME:-~/.local/state}/agent-orbit/layout.json`** (`0600`):
  selected column count and card order.
- **`$XDG_RUNTIME_DIR/agent-orbit/pace-*.png`** (`0700` dir): ephemeral tray
  badge icons; Orbit keeps at most the latest two files.
- **D-Bus service:** `io.github.piotr_adamski.AgentOrbit`, exposing
  `/StatusNotifierItem` (`org.kde.StatusNotifierItem`) and `/StatusNotifierMenu`
  (`com.canonical.dbusmenu`).
