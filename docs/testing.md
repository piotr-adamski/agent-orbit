# Testing and validation

## Local validation suite

Run from the repository root:

```bash
bash scripts/validate.sh
```

This script does **not** start the desktop service, touch
`$XDG_STATE_HOME/agent-orbit`, or call any signed-in CLI. It runs four checks:

1. **Shell syntax check:** `bash -n scripts/*.sh`.
2. **Bytecode compilation:** `python3 -m py_compile src/agent_orbit/*.py tests/*.py`.
3. **Unit tests (`tests/test_orbit.py`):** 18 tests covering color thresholds,
   baseline pace math, cross-window lockouts, early-period diurnal
   stabilization, capped empirical prior & `6h`/`<3%` early weekly warmup,
   near-reset exhaustion deadband (`30m` weekly / `5m` 5-hour), mid-period quota
   jumps vs. noise, reset jitter and clock skew, blocked/idle 5-hour buckets
   (including drifting `now + 5h` resets), Claude header, explicit-year/`at`,
   and year-rollover parsing, Antigravity fraction clamping, expiry/series
   isolation, EN/PL localization, and `resolve_bin()` overrides.
4. **Offscreen Cairo render:** validates all bundled SVG icons load through
   `GdkPixbuf`/librsvg and renders both `Canvas.dashboard` and `Canvas.activity`
   on synthetic data in English and Polish.

## Synthetic fixtures only

All tests and screenshots must use synthetic quota samples. Never commit real
`quotas.json` history, local session JSONL logs, account IDs, or tokens.

## CI workflows

Two GitHub Actions workflows run on every push to `main`, every pull request,
and manual dispatch:

- **CI (`.github/workflows/ci.yml`):** installs native GTK/Cairo/Dbusmenu/librsvg
  packages on Ubuntu 24.04 and runs `bash scripts/validate.sh`.
- **Secret scan (`.github/workflows/security.yml`):** runs Gitleaks across full
  Git history with values redacted and read-only permissions.
