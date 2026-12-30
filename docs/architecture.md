# Architecture and forecast model

## Modules

- `src/agent_orbit/orbit.py`: GTK 3 `Gtk.Application`, window lifecycle,
  background polling loop (every 5 minutes, plus 3 seconds after a reset),
  desktop notifications, and layout preferences.
- `src/agent_orbit/indicator.py`: custom `org.kde.StatusNotifierItem` and
  `com.canonical.dbusmenu` implementation rendering color-coded tray badges as
  ARGB32 PNG icons.
- `src/agent_orbit/panel.py` & `layout.py`: Cairo rendering of dashboard cards,
  projection charts (with calendar-midnight grid lines), compact 5-hour bars,
  activity token histograms, and drag-to-reorder 1/2/3-column layouts.
- `src/agent_orbit/providers.py`: subprocess adapters for Codex
  (`app-server` JSON-RPC), Claude Code (isolated `tmux` safe-mode `/usage`),
  and Antigravity (`agy usage --json`), with portable binary lookup via
  `resolve_bin()`.
- `src/agent_orbit/monitor.py`: state persistence (21-day rolling history),
  period matching, forecast engine (`_pace_detail()` / `pace()` / `forecast()`
  / `is_idle()`), and RAM-only local token counter indexing (`Activity`).
- `src/agent_orbit/i18n.py`: English (default) and Polish string tables.

## Forecast model (`pace`)

1. **Period matching (`same_period`):** samples belong to the same reset
   window when reset timestamps match within `180s` (weekly) or `90s` (5-hour),
   absorbing minor backend jitter. Minor clock skew before period start
   (`7200s` weekly / `600s` 5-hour) is clamped cleanly to elapsed `0`.
2. **Mid-period jump segmentation (`_clean_segment`):** if remaining quota
   jumps upward by `>= 5 p.p.` relative to the previous sample or `>= 8 p.p.`
   relative to the segment's running minimum (for example during a promotional
   limit increase), Orbit starts a new burn-rate segment instead of dividing
   remaining usage across the entire prior week. Small jitter (`~0.2–1.5%`) is
   ignored.
3. **Stabilization floor, empirical prior & deadband (`_prior_rate`):** during
   the early portion of a period (`< 24h` weekly, `< 1h` 5-hour; with an
   extended `6h` weekly warmup while usage is `< 3%` to avoid 1% quantization
   noise), raw extrapolation is replaced by a stabilized rate anchored on
   `obs_at` (last observation time). When earlier complete segments exist in the
   21-day history (`>= 48h` weekly / `>= 1h` 5-hour, ignoring flat `0%` tails
   after exhaustion), the effective prior is capped at
   `min(prior, raw_rate, 100 / period)` and blended smoothly toward the floor
   rate as elapsed time approaches the floor. Large real bursts (e.g., `50%`
   consumed in 2 hours) still project exhaustion immediately. Near-reset
   exhaustion projections within the final `30m` (weekly) or `5m` (5-hour) are
   treated as tight finishes (`orange`) instead of flickering `red`.
4. **Cross-window lockout & idle detection (`resume_time` / `longer_blocker` / `is_idle`):**
   if a sibling limit in the same pool is exhausted, projected burn pauses until
   that sibling resets. Conversely, a 5-hour window disabled because the weekly
   limit is at `0%` displays as blocked rather than missing a reset time. An
   unused 5-hour window — either `left >= 99.9%` with `reset=None` or
   `left >= 99.99%` with a drifting reset within `120s` of `now + 5h` — is
   reported as inactive. Warmup vs. post-jump messages use the explicit `jumped`
   flag returned by `_pace_detail()`.

## Color thresholds

- **Blue:** projected `> 20%` remaining at reset
- **Green:** projected `10–20%` remaining at reset
- **Orange:** projected `< 10%` remaining at reset
- **Red:** projected exhaustion before reset (or currently `0%`)
- **Muted:** warmup, post-jump collection, blocked, idle, or stale data
