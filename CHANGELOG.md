# Changelog

All notable changes to Orbit are documented in this file.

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
