"""Quota queries through the three signed-in CLIs. No credential exports."""
import json
import os
import re
import shutil
import subprocess as sp
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from i18n import tr

HOME = Path.home()
DAY = 86400
WEEK = 7 * DAY
SESSION = 5 * 3600
NAMES = ('Codex', 'Claude', 'Antigravity')


class Unavailable(Exception):
    pass


def resolve_bin(name, env_var):
    override = os.environ.get(env_var, '').strip()
    if override:
        if os.path.isfile(override) and os.access(override, os.X_OK):
            return override
        raise Unavailable(tr('cli_not_found', name=override))
    found = shutil.which(name)
    if found:
        return found
    for candidate in (HOME / '.local/bin' / name, Path('/usr/local/bin') / name, Path('/usr/bin') / name):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    raise Unavailable(tr('cli_not_found', name=name))


def bucket(group, period, remaining, reset):
    if not 0 <= remaining <= 100:
        raise ValueError('Percentage outside quota range')
    return dict(group=group, period=period, left=round(remaining, 3), reset=int(reset) if reset else None)


def codex():
    codex_bin = resolve_bin('codex', 'ORBIT_CODEX_BIN')
    # Keep stdin open until the server has returned the quota response.
    with sp.Popen([codex_bin, 'app-server'], stdin=sp.PIPE, stdout=sp.PIPE,
                  stderr=sp.DEVNULL, cwd=HOME, text=True) as server:
        def rpc(msg):
            server.stdin.write(json.dumps(msg) + '\n')
            server.stdin.flush()
            if 'id' in msg:
                for line in server.stdout:
                    reply = json.loads(line)
                    if reply.get('id') == msg['id']:
                        if 'error' in reply:
                            raise Unavailable(tr('codex_check_session'))
                        return reply['result']
                raise Unavailable(tr('codex_closed'))
        try:
            rpc(dict(id=1, method='initialize', params={'clientInfo': dict(name='agent_orbit', title='Orbit', version='0.1.0')}))
            rpc(dict(method='initialized', params={}))
            resp = rpc(dict(id=2, method='account/rateLimits/read'))
            data = (resp.get('rateLimitsByLimitId') or {}).get('codex') or resp['rateLimits']
            return [bucket('', w['windowDurationMins'] * 60, 100 - w['usedPercent'], w.get('resetsAt'))
                    for w in (data['primary'], data.get('secondary')) if w]
        finally:
            server.stdin.close()


def antigravity_rows(data):
    rows = []
    for group in data['command']['data']['groups']:
        name = {'Gemini Models': 'Gemini', 'Claude and GPT models': 'Claude and GPT'}.get(group['name'], group['name'])
        for b in group['buckets']:
            period = {'Weekly Limit Remaining': WEEK, 'Five Hour Limit Remaining': SESSION}[b['name']]
            reset = datetime.fromisoformat(b['reset_time']).timestamp() if b.get('reset_time') else None
            remaining = min(100, max(0, b['remaining_fraction'] * 100))
            rows.append(bucket(name, period, remaining, reset))
    return rows


def antigravity():
    agy_bin = resolve_bin('agy', 'ORBIT_AGY_BIN')
    result = sp.run([agy_bin, 'usage', '--json'], cwd=HOME, capture_output=True)
    if result.returncode:
        raise Unavailable(tr('agy_check_session'))
    return antigravity_rows(json.loads(result.stdout))


def reset_time(line, now):
    match = re.search(r'Resets\s+(?:(\w{3})\s+(\d{1,2})(?:,?\s+(\d{4}))?,?\s+(?:at\s+)?)?(\d{1,2})(?::(\d\d))?\s*(am|pm)?\s*\(([^)]+)\)', line, re.I)
    if not match:
        return None
    month, day, year, hour, minute, half, zone = match.groups()
    zone = ZoneInfo(zone)
    today = datetime.fromtimestamp(now, zone)
    hour = int(hour) if not half else int(hour) % 12 + (12 if half.lower() == 'pm' else 0)
    if month:
        n = 'jan feb mar apr may jun jul aug sep oct nov dec'.split().index(month.lower()) + 1
        yr = int(year) if year else today.year + int(n < today.month)
        target = datetime(yr, n, int(day), hour, int(minute or 0), tzinfo=zone)
        if not year and (target - today).days > 180:
            target = target.replace(year=target.year - 1)
    else:
        target = today.replace(hour=hour, minute=int(minute or 0), second=0, microsecond=0)
        if target < today - timedelta(minutes=1):
            target += timedelta(days=1)
    return target.timestamp()


def claude_rows(pane, now):
    rows = []
    parts = re.split(r'(?mi)^\s*(Current session|Current week \(all models\)|Current week \([^\n)]+\)|Current week|Usage credits|Extra usage)(?:[ \t]*·[^\n]*)?[ \t]*$', pane)
    for title, section in zip(parts[1::2], parts[2::2]):
        title = title.strip().lower()
        if title not in ('current session', 'current week (all models)', 'current week'):
            continue
        value = re.search(r'(\d+(?:\.\d+)?)%\s*(used|left|remaining)', section, re.I)
        if value:
            left = float(value[1])
            rows.append(bucket('', SESSION if title == 'current session' else WEEK,
                               100 - left if value[2].lower() == 'used' else left, reset_time(section, now)))
    return rows


def claude():
    claude_bin = resolve_bin('claude', 'ORBIT_CLAUDE_BIN')
    tmux_bin = resolve_bin('tmux', 'ORBIT_TMUX_BIN')
    cwd = Path(os.environ.get('ORBIT_CLAUDE_CWD') or HOME)
    auth = sp.run([claude_bin, 'auth', 'status', '--json'], capture_output=True)
    if not json.loads(auth.stdout)['loggedIn']:
        raise Unavailable(tr('claude_login'))
    # An isolated terminal for the built-in /usage screen. Never confirm dialogs.
    sock = 'orbit-' + os.urandom(8).hex()
    def tm(*args):
        return sp.run([tmux_bin, '-L', sock, '-f', '/dev/null', *args],
                      cwd=cwd, text=True, capture_output=True, timeout=4).stdout
    try:
        tm('new-session', '-d', '-x', '130', '-y', '65', claude_bin,
           '--safe-mode', '--strict-mcp-config', '--tools', '')
        sent = False
        end = time.monotonic() + 21
        while time.monotonic() < end:
            time.sleep(.35)
            pane = tm('capture-pane', '-p')
            if not sent and 'Safe mode:' in pane and re.search(r'^\s*❯', pane, re.M):
                time.sleep(.5)
                tm('send-keys', '-l', '/usage')
                time.sleep(.35)
                tm('send-keys', 'Enter')
                sent = True
            elif sent and 'Current' in pane:
                rows = claude_rows(pane, time.time())
                if rows:
                    return rows
            elif 'Trust this folder?' in pane:
                raise Unavailable(tr('claude_trust_folder', path=str(cwd)))
        raise Unavailable(tr('claude_check_usage'))
    finally:
        tm('kill-server')


if __name__ == '__main__':
    import sys
    try:
        rows = dict(zip(NAMES, (codex, claude, antigravity)))[sys.argv[1]]()
        if not rows:
            raise Unavailable(tr('cli_no_limits'))
        print(json.dumps({'rows': rows, 'at': int(time.time())}))
    except Unavailable as e:
        print(json.dumps({'error': str(e)}))
    except (OSError, ValueError, KeyError, TypeError, sp.SubprocessError) as e:
        print(json.dumps({'error': tr('cli_read_error', err=type(e).__name__)}))
