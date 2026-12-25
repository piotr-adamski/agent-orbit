# Installation and troubleshooting

## Requirements

- Linux desktop running **GNOME Shell** with AppIndicator / `StatusNotifierItem`
  support (for example `gnome-shell-extension-appindicator`).
- **Python 3.10+**
- Native introspection libraries:
  - Debian / Ubuntu:
    ```bash
    sudo apt-get install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0 gir1.2-dbusmenu-glib-0.4 librsvg2-common
    ```
- Any combination of the supported CLIs, already signed in:
  - **Codex CLI** (`codex login status`)
  - **Claude Code** (`claude auth status`) plus **`tmux`** for the isolated
    `/usage` screen reader
  - **Antigravity CLI** (`agy login --status`)

Missing CLIs do not crash Orbit — their card shows a clear status message while
the other providers keep updating.

## Install

```bash
bash scripts/install-user.sh
```

This copies `src/agent_orbit/` into `${XDG_DATA_HOME:-~/.local/share}/agent-orbit`,
installs `systemd/agent-orbit.service` into
`${XDG_CONFIG_HOME:-~/.config}/systemd/user/agent-orbit.service`, reloads the
user daemon, and runs `systemctl --user enable --now agent-orbit.service`.

Pass `--no-enable` if you want to copy files without starting the service.

## Verify installation

```bash
systemctl --user status agent-orbit.service --no-pager
journalctl --user -u agent-orbit.service -n 20 --no-pager
```

You should see `active (running)` with no Python tracebacks, and the Orbit
badges should appear in the GNOME top bar within ~30 seconds.

See [docs/configuration.md](configuration.md) for all environment variables,
custom icon overrides, keyboard shortcuts, and state file locations.

## Language and binary overrides

Set overrides in a systemd drop-in (`systemctl --user edit agent-orbit.service`):

```ini
[Service]
Environment=ORBIT_LANG=en
Environment=ORBIT_CODEX_BIN=/path/to/codex
Environment=ORBIT_CLAUDE_BIN=/path/to/claude
Environment=ORBIT_CLAUDE_CWD=/path/to/trusted-dir
```

## Uninstall

```bash
bash scripts/uninstall-user.sh
```

Local history in `${XDG_STATE_HOME:-~/.local/state}/agent-orbit` is preserved
by default. Pass `--purge-state` to delete it as well.

## Troubleshooting

- **Tray icon does not appear:** verify your AppIndicator / StatusNotifierItem
  GNOME extension is enabled and check `systemctl --user status agent-orbit.service`.
- **`Claude requires trusting directory ...`:** open Claude Code once in that
  directory to accept its trust prompt, or set `ORBIT_CLAUDE_CWD` to an already
  trusted directory.
- **No `codex` / `claude` / `agy` found:** systemd user services can have a
  minimal `PATH`. Orbit checks `PATH`, `~/.local/bin`, `/usr/local/bin`, and
  `/usr/bin`; set `ORBIT_*_BIN` if a CLI lives elsewhere.
- **Check logs:**
  ```bash
  journalctl --user -u agent-orbit.service -n 50 --no-pager
  ```
