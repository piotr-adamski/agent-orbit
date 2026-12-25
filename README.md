# Orbit

[![CI](https://github.com/piotr-adamski/agent-orbit/actions/workflows/ci.yml/badge.svg)](https://github.com/piotr-adamski/agent-orbit/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

A lightweight Linux GNOME desktop monitor and reset-day quota forecaster for
**Codex**, **Claude Code**, and **Antigravity** CLIs.

<img src="src/agent_orbit/assets/orbit.svg" alt="Orbit logo" width="64">

Orbit queries your already signed-in local CLIs every 5 minutes without
exporting tokens, renders color-coded weekly quota badges in the GNOME top bar
(`StatusNotifierItem`), and forecasts remaining allowance at reset time.

## Features

- **Three CLIs in one view:** Codex (`codex app-server`), Claude Code
  (`/usage` inside an isolated `tmux` safe-mode session), and Antigravity
  (`agy usage --json`).
- **Accurate reset-day forecasting:**
  - Uses a 24-hour stabilization floor for weekly windows (1 hour for 5-hour
    windows) so a single heavy session right after a reset does not trigger a
    false exhaustion alarm.
  - Retains 21 days of local history to estimate an empirical prior burn rate
    during the first day of a new period.
  - Detects mid-period quota jumps (`>= 5 p.p.` increase or `>= 8 p.p.` above
    running minimum) and resets the burn-rate segment while ignoring small
    measurement noise.
  - Tolerates reset-timestamp jitter (`±180s` weekly / `±90s` 5h) and minor
    clock skew/DST shifts.
  - Accounts for pauses when another limit in the same pool is exhausted and
    clearly distinguishes blocked and idle 5-hour sessions.
- **GNOME top-bar widget & panel:** color-coded PNG badges (`>20%` blue,
  `10–20%` green, `<10%` orange, exhausted before reset red), drag-to-reorder
  cards, 1/2/3-column layouts, calendar-midnight grid lines on multi-day charts,
  and an Activity tab showing local token counts without conversation text.
- **Bilingual UI:** English by default, Polish automatically when `ORBIT_LANG=pl`
  or system locale starts with `pl`.
- **Privacy first:** no credential exports, no telemetry, local state stored in
  `$XDG_STATE_HOME/agent-orbit` with `0700`/`0600` permissions.

## Quick start

See [docs/installation.md](docs/installation.md) for system prerequisites.

```bash
git clone https://github.com/piotr-adamski/agent-orbit.git
cd agent-orbit
bash scripts/install-user.sh
```

To run checks locally without installing or calling any CLI:

```bash
bash scripts/validate.sh
```

## Configuration

All settings are optional environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `ORBIT_LANG` | auto (`en` fallback) | UI language (`en` or `pl`) |
| `ORBIT_CODEX_BIN` | `PATH` / common paths | Override path to `codex` binary |
| `ORBIT_CLAUDE_BIN` | `PATH` / common paths | Override path to `claude` binary |
| `ORBIT_AGY_BIN` | `PATH` / common paths | Override path to `agy` binary |
| `ORBIT_TMUX_BIN` | `PATH` / common paths | Override path to `tmux` binary |
| `ORBIT_CLAUDE_CWD` | `$HOME` | Working directory for the isolated Claude `/usage` probe |

### Custom icons

Orbit ships clean, original Apache-2.0 SVG icons under
`src/agent_orbit/assets/`. You can override any tile/tray icon locally by
placing `<slug>.svg` or `<slug>.png` (`codex`, `claude`, or `antigravity`) in:

```text
${XDG_CONFIG_HOME:-~/.config}/agent-orbit/icons/
```

## Documentation

- [Installation & troubleshooting](docs/installation.md)
- [Architecture & forecast model](docs/architecture.md)
- [Privacy & security boundaries](docs/privacy.md)
- [Contributing](CONTRIBUTING.md) · [Security policy](SECURITY.md)

## License

Apache License 2.0 — see [LICENSE](LICENSE) and [NOTICE](NOTICE). Orbit is an
independent project and is not affiliated with OpenAI, Anthropic, Google, or
GNOME.
