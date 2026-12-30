import json
import os
import signal
import subprocess as sp
import sys
import time
from datetime import datetime
from pathlib import Path
from i18n import days as locale_days, decimal, tr
from providers import DAY, SESSION, WEEK, NAMES

ROOT = Path(__file__).parent
HOME = Path.home()
STATE = Path(os.environ.get('XDG_STATE_HOME') or HOME / '.local/state') / 'agent-orbit'
CONFIG = Path(os.environ.get('XDG_CONFIG_HOME') or HOME / '.config') / 'agent-orbit'
FILE = STATE / 'quotas.json'
INTERVAL = 300


def fetch(name):
    with sp.Popen([sys.executable, ROOT / 'providers.py', name], stdout=sp.PIPE, stderr=sp.DEVNULL,
                  start_new_session=True) as p:
        try:
            out = p.communicate(timeout=36)[0]
        except sp.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            return {'error': tr('timeout_36')}
        if p.returncode or not out:
            return {'error': tr('cli_exec_failed')}
        return json.loads(out)


def read():
    if FILE.exists():
        return json.loads(FILE.read_text())
    return {name: {'history': []} for name in NAMES}


def update(state, name, result):
    item = state[name]
    if 'error' in result:
        item['error'] = result['error']
    else:
        item.pop('error', None)
        history = item['history']
        history.append(result)
        item['history'] = [x for x in history if x['at'] > result['at'] - 21 * DAY]
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = FILE.with_suffix('.new')
    path.write_text(json.dumps(state, separators=(',', ':')))
    path.replace(FILE)


def latest(item):
    return item['history'][-1] if item['history'] else {'rows': [], 'at': 0}


def valid(item, now):
    last = latest(item)
    return ('error' not in item and 0 <= now - last['at'] < INTERVAL * 2 + 60
            and all(not b['reset'] or b['reset'] > now for b in last['rows']))


def percent(n):
    if 0 < n < .5:
        return '<1%'
    if 99.5 < n < 100:
        return '>99%'
    return f'{n:.0f}%'


def duration(seconds):
    m = max(1, round(seconds / 60))
    if m >= 1440:
        return tr('dur_days', d=m // 1440, h=m % 1440 // 60)
    if m >= 60:
        return tr('dur_hours', h=m // 60, m=m % 60)
    return tr('dur_mins', m=m)


def when(ts, now):
    dt = datetime.fromtimestamp(ts)
    delta = (dt.date() - datetime.fromtimestamp(now).date()).days
    d = {0: tr('today'), 1: tr('tomorrow')}.get(delta, locale_days()[dt.weekday()] + dt.strftime(' %d.%m'))
    return d + dt.strftime(' %H:%M')


def window(seconds):
    if seconds == WEEK:
        return tr('win_week')
    if seconds == SESSION:
        return tr('win_session')
    return tr('win_mins', m=seconds // 60)


def same_period(r1, r2, period):
    return bool(r1 and r2 and abs(r1 - r2) <= (180 if period == WEEK else 90))


def longer_blocker(b, siblings):
    return next((r for r in siblings if r['group'] == b['group']
                 and r['period'] > b['period'] and not r['left']), None)


def is_idle(b, now):
    if not b['reset'] and b['left'] >= 99.9:
        return True
    return bool(b['period'] == SESSION and b['reset'] and b['left'] >= 99.99
                and b['reset'] - now >= b['period'] - 120)


def _bucket_points(history, group, period, now):
    pts = {}
    for sample in history:
        t = sample['at']
        if t > now:
            continue
        for row in sample['rows']:
            if row['group'] == group and row['period'] == period:
                pts[t] = (row['left'], row['reset'])
    return sorted((t, l, r) for t, (l, r) in pts.items())


def _clean_segment(pts, reset, period):
    in_period = [(t, l) for t, l, r in pts if same_period(r, reset, period)]
    if not in_period:
        return [], False
    seg_start = 0
    jumped = False
    min_left = in_period[0][1]
    for i in range(1, len(in_period)):
        left = in_period[i][1]
        prev_left = in_period[i - 1][1]
        if left - prev_left >= 5.0 or left - min_left >= 8.0:
            seg_start = i
            min_left = left
            jumped = True
        elif left < min_left:
            min_left = left
    return in_period[seg_start:], jumped


def _prior_rate(pts, reset, period):
    segs = []
    cur = []
    cur_r = None
    min_left = None
    exhausted = False
    for t, l, r in pts:
        if not r or same_period(r, reset, period):
            continue
        if cur and (not same_period(r, cur_r, period) or l - cur[-1][1] >= 5.0 or l - min_left >= 8.0):
            segs.append(cur)
            cur = []
            min_left = None
            exhausted = False
        if exhausted:
            continue
        cur.append((t, l))
        cur_r = r
        min_left = l if min_left is None else min(min_left, l)
        if l <= 0:
            exhausted = True
    if cur:
        segs.append(cur)
    used_sum = 0.0
    dt_sum = 0.0
    min_seg = 2 * DAY if period == WEEK else 3600
    for seg in segs:
        if len(seg) < 2:
            continue
        dt = seg[-1][0] - seg[0][0]
        used = max(0.0, seg[0][1] - seg[-1][1])
        if dt >= min_seg and used > 0:
            used_sum += used
            dt_sum += dt
    if dt_sum >= (2 * DAY if period == WEEK else 3600):
        return used_sum / dt_sum
    return None


def resume_time(b, now, siblings):
    return max([now] + [r['reset'] for r in siblings if r['group'] == b['group']
                        and r['period'] != b['period'] and not r['left'] and r['reset']])


def _pace_detail(b, now, siblings=(), history=()):
    """Return ideal remaining %, projected remaining %, exhaustion time, and jump flag."""
    reset, length, left = b['reset'], b['period'], b['left']
    skew = 7200 if length == WEEK else 600
    if not reset or reset <= now or now < reset - length - skew:
        return None, None, None, False
    start = reset - length
    elapsed_s = max(0.0, now - start)
    elapsed = min(1.0, elapsed_s / length)
    ideal = 100.0 * (1.0 - elapsed)
    if not left:
        return ideal, 0, now, False
    if history:
        pts = _bucket_points(history, b['group'], length, now)
        seg, jumped = _clean_segment(pts, reset, length)
    else:
        pts, seg, jumped = [], [], False
    if seg and 0 <= now - seg[-1][0] <= INTERVAL * 2 + 60 and abs(seg[-1][1] - left) < 1e-6:
        obs_at = seg[-1][0]
    else:
        obs_at = now
    if jumped and seg:
        seg_t0, seg_l0 = seg[0]
        seg_dt = max(0.0, obs_at - seg_t0)
        seg_used = max(0.0, seg_l0 - left)
    else:
        seg_t0, seg_l0 = start, 100.0
        seg_dt = max(0.0, obs_at - start)
        seg_used = max(0.0, 100.0 - left)
    warmup = (3600 if jumped else 7200) if length == WEEK else 900
    if seg_dt < warmup and seg_used < 10.0:
        return ideal, None, None, jumped
    if length == WEEK and not jumped and seg_dt < 6 * 3600 and seg_used < 3.0:
        return ideal, None, None, jumped
    floor_dt = DAY if length == WEEK else 3600
    if jumped:
        floor_dt = min(floor_dt, max(seg_dt, reset - seg_t0))
    if seg_dt < floor_dt:
        floor_rate = seg_used / floor_dt
        raw_rate = seg_used / seg_dt if seg_dt > 0 else 0.0
        prior = _prior_rate(pts, reset, length) if (pts and not jumped) else None
        if prior is not None and seg_used > 0:
            eff_prior = min(prior, raw_rate, 100.0 / length)
            if floor_rate < eff_prior:
                f = seg_dt / floor_dt
                rate = (1.0 - f) * eff_prior + f * floor_rate
            else:
                rate = floor_rate
        else:
            rate = floor_rate
    else:
        rate = seg_used / seg_dt
    resume = resume_time(b, now, siblings)
    remaining = max(0.0, reset - resume)
    if rate <= 0:
        return ideal, left, None, jumped
    projected = round(left - rate * remaining, 8)
    if projected < 0:
        end = min(reset, max(now, resume + left / rate))
        margin = 1800 if length == WEEK else 300
        if end >= reset - margin:
            return ideal, 0, None, jumped
        return ideal, 0, end, jumped
    return ideal, projected, None, jumped


def pace(b, now, siblings=(), history=()):
    """Return ideal remaining %, projected remaining %, and time of exhaustion."""
    return _pace_detail(b, now, siblings, history)[:3]


def tone(projected, end):
    if end is not None:
        return 'red'
    if projected is None:
        return 'muted'
    if projected > 20:
        return 'blue'
    if projected >= 10:
        return 'green'
    return 'orange'


def date_label(ts):
    dt = datetime.fromtimestamp(ts)
    return locale_days()[dt.weekday()] + dt.strftime(' %d.%m  %H:%M')


def reserve(n):
    if n < .5 or n > 99.5:
        return percent(n)
    if 20 < n < 20.05:
        return '>20%'
    if 9.95 <= n < 10:
        return '<10%'
    return decimal(f'{n:.1f}'.rstrip('0').rstrip('.')) + '%'


def forecast(b, now, siblings=(), history=()):
    ideal, projected, end, jumped = _pace_detail(b, now, siblings, history)
    if b['reset'] and b['reset'] <= now:
        return tr('awaiting_new_period'), 'muted'
    if b['left'] == 0:
        base = tr('limit_exhausted')
        if b['reset']:
            return f"{base}  ·  {tr('returns_in', dur=duration(b['reset'] - now))}", 'red'
        return base, 'red'
    blocker = longer_blocker(b, siblings)
    if blocker:
        base = tr('blocked_by', win=window(blocker['period']))
        if blocker['reset'] and blocker['reset'] > now:
            return f"{base}  ·  {tr('returns_in', dur=duration(blocker['reset'] - now))}", 'muted'
        return base, 'muted'
    if is_idle(b, now):
        return tr('session_inactive'), 'muted'
    if ideal is None:
        return tr('no_reset_for_pace'), 'muted'
    gap = b['left'] - ideal
    if abs(gap) < .5:
        delta = tr('on_pace')
    else:
        delta = tr('gap_ahead' if gap > 0 else 'gap_behind', n=f'{abs(gap):.0f}')
    if projected is None:
        return f"{delta}  ·  {tr('limit_changed' if jumped else 'period_start')}", 'muted'
    if end:
        return f"{delta}  ·  {tr('runs_out_at', when=date_label(end))}", 'red'
    return f"{delta}  ·  {tr('left_at_reset', val=reserve(projected))}", tone(projected, end)


CODES = {'Codex': 'Cx', 'Claude': 'Cl', 'Gemini': 'AG', 'Claude and GPT': 'AC', 'Claude i GPT': 'AC'}


def weekly_badges(name, rows, now, history=()):
    badges = []
    for row in rows:
        if row['period'] != WEEK:
            continue
        _, projected, end = pace(row, now, rows, history)
        code = CODES.get(row['group'] or name, 'A')
        badges.append((code, percent(row['left']), tone(projected, end)))
    return badges or [(CODES.get(name, 'A'), '—', 'muted')]


class Activity:
    """Incremental RAM-only index of local token counters, without conversation text."""
    def __init__(self):
        self.offset = {}
        self.events = {}
        self.limits = {}

    def scan(self):
        cutoff = time.time() - WEEK
        for name, folder, pattern in [('Codex', '.codex/sessions', '*/*/*/*.jsonl'),
                                      ('Claude', '.claude/projects', '**/*.jsonl')]:
            for path in (HOME / folder).glob(pattern):
                try:
                    stat = path.stat()
                    if stat.st_mtime < cutoff:
                        continue
                    offset = self.offset.get(path, 0)
                    if stat.st_size == offset:
                        continue
                    with path.open('rb') as stream:
                        if offset < stat.st_size:
                            stream.seek(offset)
                        for line in stream:
                            if not line.endswith(b'\n'):
                                stream.seek(-len(line), 1)
                                break
                            prefix = line[:150]
                            if name == 'Codex':
                                if b'"type":"token_usage_record"' not in prefix and b'"type":"token_count"' not in prefix:
                                    continue
                            elif b'"type":"assistant"' not in line or b'"usage":' not in line:
                                continue
                            try:
                                j = json.loads(line)
                                t = int(datetime.fromisoformat(j['timestamp']).timestamp())
                                if t < cutoff:
                                    continue
                                if name == 'Codex':
                                    p = j['payload']
                                    if j['type'] == 'event_msg':
                                        quota = p.get('rate_limits')
                                        if quota and quota.get('limit_id') == 'codex':
                                            for w in (quota['primary'], quota.get('secondary')):
                                                if w and w.get('resets_at'):
                                                    self.limits[(w['resets_at'], t)] = 100 - w['used_percent']
                                        continue
                                    u = p['usage']
                                    self.events[(name, p['response_id'])] = (t, u['total_tokens'], u['cached_input_tokens'])
                                elif j['type'] == 'assistant':
                                    m = j['message']
                                    u = m['usage']
                                    cached = u.get('cache_read_input_tokens', 0)
                                    total = u['input_tokens'] + u['output_tokens'] + u.get('cache_creation_input_tokens', 0) + cached
                                    self.events[(name, m['id'], j.get('requestId'))] = (t, total, cached)
                            except (KeyError, ValueError, TypeError):
                                continue
                        self.offset[path] = stream.tell()
                except FileNotFoundError:
                    continue
        self.events = {k: v for k, v in self.events.items() if v[0] >= cutoff}
        self.limits = {k: v for k, v in self.limits.items() if k[1] >= cutoff}
        return list((k[0], *v) for k, v in self.events.items()), self.limits.copy()


def series(name, history, b, limits):
    points = {}
    if name == 'Codex':
        points.update((t, v) for (reset, t), v in limits.items() if same_period(reset, b['reset'], b['period']))
    for sample in history:
        for row in sample['rows']:
            if (row['group'] == b['group'] and row['period'] == b['period']
                    and (row['reset'] == b['reset'] or same_period(row['reset'], b['reset'], b['period']))):
                points[sample['at']] = row['left']
    return sorted(points.items())
