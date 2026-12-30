# Changelog

All notable changes to Orbit are documented in this file.

## Unreleased

### Fixed
- Reset-day forecast accuracy across Codex, Claude Code, and Antigravity:
  - prevented inflated early-period projections by ignoring flat `0%` tails and
    requiring longer prior segments (`48h` weekly, `1h` 5-hour) in `_prior_rate()`,
    and capping effective priors at `min(prior, raw_rate, 100 / period)`;
  - extended early weekly warmup to `6h` while usage is still `< 3%` to avoid
    1% quantization false alarms;
  - added near-reset exhaustion deadbands (`30m` weekly, `5m` 5-hour) to prevent
    rounding noise from flickering between `orange` and `red`;
  - switched warmup/jump messaging in `forecast()` and `panel.py` to use the
    explicit `jumped` flag from `_pace_detail()` instead of `ideal < 95`.
- Parsed explicit year and optional `at` in Claude Code `/usage` reset
  timestamps (e.g. `Resets Jan 5, 2027, 10pm (Europe/Warsaw)`), avoiding
  missing reset times across year boundaries and safely handling leap days.
- Detected idle 5-hour sessions reporting `100%` remaining with a drifting
  `now + 5h` reset timestamp (Antigravity Gemini) via `is_idle()`.

## 0.1.0 - 2026-12-25

Initial open-source release of Orbit.

### Added
- Local GNOME desktop quota monitor with StatusNotifierItem tray badges and a
  GTK 3 / Cairo panel for Codex, Claude Code, and Antigravity CLIs.
- Reset-day forecast engine with:
  - 21-day local history retention for empirical prior burn-rate estimation;
  - daily/hourly floor stabilization (24h for weekly, 1h for 5-hour windows) to
    prevent early-period extrapolation spikes;
  - mid-period quota jump detection (resets burn-rate segment on >=5 p.p. jumps
    without reacting to small measurement noise);
  - reset-time jitter/clock-skew tolerance and year-rollover protection;
  - sibling lockout handling and distinct states for blocked and idle 5-hour windows.
- Calendar-midnight vertical grid lines on multi-day projection charts.
- English (default) and Polish UI localization controlled by `ORBIT_LANG` or
  system locale (`LC_ALL`, `LC_MESSAGES`, `LANG`).
- Portable binary resolution via `ORBIT_CODEX_BIN`, `ORBIT_CLAUDE_BIN`,
  `ORBIT_AGY_BIN`, `ORBIT_TMUX_BIN`, `PATH`, and common user/system paths.
- Original Apache-2.0 SVG icons with optional user overrides under
  `${XDG_CONFIG_HOME:-~/.config}/agent-orbit/icons/`.
- Per-user systemd service, install/uninstall scripts, and validation suite.
- GitHub Actions CI (tests + offscreen Cairo render) and Gitleaks secret scan.
