# Reset-day forecasting model

Orbit forecasts each quota window (`7 days` and `5 hours`) independently using
`pace(b, now, siblings=(), history=())` and `forecast(b, now, siblings=(), history=())`
in `src/agent_orbit/monitor.py`.

## Design goals

- Avoid false exhaustion alarms caused by extrapolating a single heavy session
  at the start of a new period across 24/7 for an entire week.
- Handle mid-period quota increases (for example promotional 2× limit resets)
  without dividing current remaining usage across the full elapsed week.
- Stay resilient to minor backend jitter, clock skew, and DST boundaries.
- Reflect lockouts across windows of the same pool accurately.

## Algorithm steps

1. **Period matching (`same_period`):**
   Samples belong to the same reset window when their reset timestamps differ
   by at most `180s` (weekly) or `90s` (5-hour). Clock skew before the computed
   period start is tolerated up to `7200s` (weekly) or `600s` (5-hour) and
   clamped to `elapsed = 0`.

2. **Observation anchor (`obs_at`):**
   If the latest matching sample in `history` matches the current remaining
   percentage and is fresh (within `INTERVAL * 2 + 60` = `660s`), its timestamp
   anchors elapsed time so the forecast does not drift downward between 5-minute
   polls.

3. **Mid-period jump segmentation (`_clean_segment`):**
   Scanning samples inside the current reset window chronologically, Orbit
   starts a new burn-rate segment whenever remaining quota jumps upward by:
   - `>= 5.0` percentage points from the previous sample, **or**
   - `>= 8.0` percentage points from the segment's running minimum.

   Small upward noise (such as `0.2–1.5%` rolling jitter observed in provider
   APIs) does not reset the segment.

4. **Warmup window:**
   Before projecting a final value, Orbit waits briefly unless consumption is
   already significant (`seg_used >= 10%`):
   - Weekly (new period): `2 hours` (`7200s`), or `6 hours` (`21600s`) while
     cumulative usage is still `< 3%` (avoids 1% quantization noise)
   - Weekly (after mid-period jump): `1 hour` (`3600s`)
   - 5-hour session: `15 minutes` (`900s`)

   `forecast()` and `panel.py` use the explicit `jumped` flag from
   `_pace_detail()` rather than guessing from `ideal < 95` when reporting
   **limit changed** vs **start of period**.

5. **Stabilization floor & empirical prior (`_prior_rate`):**
   Orbit keeps up to `21 days` of local history. When a segment is younger than
   the stabilization floor (`24h` for weekly, `1h` for 5-hour; capped at
   remaining window length after a mid-period jump):
   - Minimum floor rate: `floor_rate = seg_used / floor_dt`.
   - Raw segment rate: `raw_rate = seg_used / seg_dt`.
   - If prior complete segments exist (`>= 48h` each and `>= 48h` total for
     weekly; `>= 1h` each and `>= 1h` total for 5-hour), Orbit computes the
     historical average `prior`, excluding flat `0%` tails after quota
     exhaustion inside each segment.
   - When `not jumped` and `seg_used > 0`, the effective prior is capped so
     historical bursts never override a calm new period:
     `eff_prior = min(prior, raw_rate, 100 / period)`.
   - If `floor_rate < eff_prior`, Orbit blends smoothly from `eff_prior` toward
     `floor_rate` using `f = seg_dt / floor_dt`:
     `rate = (1 - f) * eff_prior + f * floor_rate`.
   - Otherwise `rate = floor_rate`.
   - After the stabilization floor, `rate = seg_used / seg_dt`.

   A heavy burst (for example consuming `50%` in 2 hours) still exceeds the
   floor rate and immediately projects exhaustion before reset.

6. **Near-reset exhaustion deadband:**
   When projected usage crosses `0%` only within the final `30 minutes` of a
   weekly window or `5 minutes` of a 5-hour window, Orbit treats it as a tight
   finish (`orange`, `0%`) instead of flickering to a `red` early-exhaustion
   alarm due to small provider rounding noise.

7. **Cross-window lockout & idle sessions (`resume_time`, `longer_blocker`, `is_idle`):**
   If another window in the same pool is exhausted (`left == 0`) with a future
   reset timestamp, burn is assumed paused until that sibling resets. When a
   longer window is exhausted (for example a weekly pool at `0%`), its 5-hour
   sibling displays **Blocked by 7 days limit** instead of a missing reset time.
   An unused 5-hour session — either `left >= 99.9%` with `reset=None` or
   `left >= 99.99%` with a drifting reset within `120s` of `now + 5h` — displays
   **Session inactive · full limit**.

## Color thresholds

| Tone | Condition | Meaning |
| --- | --- | --- |
| `blue` | `projected > 20%` | Comfortable buffer at reset |
| `green` | `10% <= projected <= 20%` | Healthy remaining margin |
| `orange` | `0% <= projected < 10%` (no early exhaustion) | Tight margin before reset |
| `red` | `left == 0` or exhausts before reset | Limit runs out before renewal |
| `muted` | warmup, post-jump, blocked, inactive, stale | Not enough valid pace signal |

## Worked examples

- **Early evening session:** `6%` used in `4.8h` of a new 7-day window. Raw
  extrapolation would warn of exhaustion mid-week. With the 24h floor, Orbit
  projects a safe positive balance at reset (`blue`).
- **Sudden burst:** `50%` used in `2h` of a new 7-day window. Even divided by
  the 24h floor, burn rate exhausts the remaining `50%` within ~24h and alerts
  immediately (`red`).
- **Mid-period 2× reset:** remaining quota jumps from `37%` to `89%` with the
  same reset timestamp. Orbit resets the segment, shows **limit changed ·
  collecting pace** (`muted`) for 1 hour, and then forecasts from the `89%`
  baseline.
- **Exhausted weekly pool:** weekly `Claude & GPT` is `0%`, 5-hour reports
  `100%` with `reset=None` (`disabled: true`). The 5-hour row renders as
  **Blocked by 7 days limit** (`muted`) with the weekly reset countdown.
