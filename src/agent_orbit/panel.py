import math
from functools import lru_cache
from datetime import datetime, timedelta
import cairo
import gi
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GdkPixbuf
from i18n import group_label, tr
from monitor import (CONFIG, DAY, WEEK, ROOT, _pace_detail, forecast, is_idle, latest, longer_blocker,
                     pace, percent, date_label, series, valid, window, tone, reserve, resume_time)

BG = '#10141d'
INK = '#f0f4fc'
SUB = '#a1adc3'
SOFT = '#7e8da8'
ACCENTS = {'Codex': '#65e2bd', 'Claude': '#ff9d73', 'Antigravity': '#aa9aff'}
TINT = {'blue': '#65b4ff', 'green': '#50df9a', 'orange': '#ffab50', 'red': '#ff6e79', 'muted': SUB}


def rgba(h, a=1):
    return (*(int(h[i:i+2], 16) / 255 for i in (1, 3, 5)), a)


def icon_path(name):
    slug = {'Codex': 'codex', 'Claude': 'claude', 'Antigravity': 'antigravity'}[name]
    for ext in ('.svg', '.png'):
        custom = CONFIG / 'icons' / (slug + ext)
        if custom.is_file():
            return str(custom)
    return str(ROOT / 'assets' / (slug + '.svg'))


@lru_cache(maxsize=12)
def brand(name, size):
    return GdkPixbuf.Pixbuf.new_from_file_at_scale(icon_path(name), size, size, True)


class Canvas:
    chart_height = 57

    def __init__(self, cr, width):
        self.c = cr
        self.w = width
        self.r = width - 34
        self.rows = []
        self.history = []

    def color(self, h, opacity=1):
        self.c.set_source_rgba(*rgba(h, opacity))

    def text(self, x, y, s, size=13, color=INK, bold=False, align=0, limit=None):
        c = self.c
        c.select_font_face('Lato', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        c.set_font_size(size)
        w = c.text_extents(s).x_advance
        if limit and w > limit:
            c.set_font_size(size * limit / w)
            w = limit
        self.color(color)
        c.move_to(round(x - w * align), round(y))
        c.show_text(s)
        return w

    def rect(self, x, y, w, h, r, fill, alpha=1, stroke=None):
        c = self.c
        r = min(w / 2, h / 2, r)
        c.new_sub_path()
        for i, (cx, cy) in enumerate(((x + w - r, y + r), (x + w - r, y + h - r), (x + r, y + h - r), (x + r, y + r))):
            c.arc(cx, cy, r, (i - 1) * math.pi / 2, i * math.pi / 2)
        c.close_path()
        if isinstance(fill, str):
            self.color(fill, alpha)
        else:
            c.set_source(fill)
        c.fill_preserve()
        if stroke:
            self.color(stroke, .92)
            c.set_line_width(1)
            c.stroke()
        c.new_path()

    def dot(self, x, y, r, color, alpha=1):
        self.c.arc(x, y, r, 0, 2 * math.pi)
        self.color(color, alpha)
        self.c.fill()

    def line(self, x, y, xx, yy, color, a=1, lw=1):
        c = self.c
        c.set_line_width(lw)
        c.move_to(x, y)
        c.line_to(xx, yy)
        self.color(color, a)
        c.stroke()

    def icon(self, name, x, y, size):
        c = self.c
        c.save()
        Gdk.cairo_set_source_pixbuf(c, brand(name, size), x - size / 2, y - size / 2)
        c.paint()
        c.restore()

    def card(self, y, h, name, status, good):
        gradient = cairo.LinearGradient(16, y, self.w - 16, y + h * .45)
        gradient.add_color_stop_rgba(0, *rgba({'Codex': '#1a2e30', 'Claude': '#302528', 'Antigravity': '#25263e'}[name]))
        gradient.add_color_stop_rgba(.66, *rgba('#1b2230'))
        gradient.add_color_stop_rgba(1, *rgba('#1a202d'))
        self.rect(15.5, y + .5, self.w - 31, h - 1, 18, gradient, stroke='#313a4b')
        self.icon(name, 47, y + 28, 28)
        self.text(70, y + 34, name, 19, INK, True)
        for dx in (0, 5):
            for dy in (-5, 0, 5):
                self.dot(max(self.w / 2, 257) + dx, y + 28 + dy, 1.35, SOFT, .8)
        color = SOFT if good else TINT['orange']
        w = self.text(self.r, y + 32, status, 12.5, SUB, True, 1, 200)
        self.dot(self.r - w - 11, y + 28, 3.4, color)
        self.dot(self.r - w - 11, y + 28, 6, color, .10)

    def bar(self, x, y, w, h, b, now, color):
        ideal = None if is_idle(b, now) else pace(b, now)[0]
        left = b['left']
        if not left:
            color = TINT['red']
        gap = 4 if h > 9 else 2
        n = 10 if w > 300 else 5
        width = (w - (n - 1) * gap) / n
        grad = cairo.LinearGradient(x, y, x + w, y)
        grad.add_color_stop_rgba(0, *rgba(color, .72))
        grad.add_color_stop_rgba(1, *rgba(color))
        for i in range(n):
            pos = x + i * (width + gap)
            self.rect(pos, y, width, h, 3.5, '#394355', .9)
            fraction = min(1, max(0, left / 100 * n - i))
            if fraction:
                self.rect(pos, y, width * fraction, h, 3.5, grad)
        if ideal is not None:
            pos = x + w * ideal / 100
            self.rect(pos - 2.5, y - 3, 5, h + 6, 2.5, BG)
            self.rect(pos - 1, y - 2, 2, h + 4, 1, INK)

    def prediction(self, b, now, y, large=False):
        msg, tn = forecast(b, now, self.rows, self.history)
        color = TINT[tn]
        self.dot(38, y - 4, 3, color)
        self.text(49, y, msg, 13.4 if large else 12.8, color, True, limit=self.r - 50)

    def projection(self, b, now, y, height):
        ideal, projected, end, jumped = _pace_detail(b, now, self.rows, self.history)
        color = TINT[tone(projected, end)]
        reset = b['reset']
        label = group_label(b['group']) or tr('summary_now')
        self.text(34, y + 18, label, 14, INK, True, limit=105)
        offset = min(105, self.c.text_extents(label).x_advance) + 44
        self.text(offset, y + 19, percent(b['left']), 21, INK, True)
        if not b['left']:
            summary = tr('summary_exhausted')
        elif end:
            summary = tr('summary_runs_out', when=date_label(end))
        elif projected is not None:
            summary = tr('summary_left_at_reset', val=reserve(projected))
        elif ideal is not None:
            summary = tr('summary_limit_changed' if jumped else 'summary_period_start')
        else:
            summary = tr('summary_no_forecast')
        self.text(self.r, y + 18, summary, 15, color, True, 1, self.r - offset - 70)
        top = y + 30
        x = 40
        right = self.r - 6
        w = right - x
        base = top + height
        self.rect(x - 6, top - 4, w + 12, height + 9, 8, BG, .53)
        if reset and reset - now > DAY:
            tick = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
            while tick.timestamp() < reset:
                tx = x + w * (tick.timestamp() - now) / (reset - now)
                self.line(tx, top + 1, tx, base, SOFT, .17)
                tick += timedelta(days=1)
        else:
            for i in range(1, 6):
                self.line(x + w * i / 6, top + 1, x + w * i / 6, base, SOFT, .17)
        for i in (0, .5, 1):
            self.line(x, top + height * i, right, top + height * i, SOFT, .22)
        current = base - height * b['left'] / 100
        if ideal is not None:
            c = self.c
            c.set_dash([3, 4])
            self.line(x, base - height * ideal / 100, right, base, INK, .65, 1.3)
            c.set_dash([])
            if projected is not None:
                # The horizontal segment covers a lockout in the other window.
                resume = min(reset, resume_time(b, now, self.rows))
                hold = x + w * (resume - now) / (reset - now) if b['left'] else x
                finish = x + w * (end - now) / (reset - now) if end else right
                stop = base - height * projected / 100
                fade = cairo.LinearGradient(0, top, 0, base)
                fade.add_color_stop_rgba(0, *rgba(color, .33))
                fade.add_color_stop_rgba(1, *rgba(color, .03))
                c.move_to(x, base)
                c.line_to(x, current)
                c.line_to(hold, current)
                c.line_to(finish, stop)
                c.line_to(finish, base)
                c.close_path()
                c.set_source(fade)
                c.fill()
                if end:
                    self.rect(finish, top, right - finish, height, 3, color, .095)
                    self.line(finish, top, finish, base, color, .62, 1.3)
                    self.line(finish, base, right, base, color, .48, 1.5)
                    if right - finish > 130:
                        cx = (right + finish) / 2
                        cy = top + height / 2
                        self.rect(cx - 59, cy - 10, 118, 20, 7, '#32222e')
                        self.text(cx, cy + 4, tr('chart_pause_label'), 12, color, True, .5)
                if hold > x:
                    self.line(x, current, hold, current, color, .9, 2.4)
                self.line(hold, current, finish, stop, color, 1, 2.4)
                self.dot(finish, stop, 5.3, BG)
                self.dot(finish, stop, 3.8, color)
        self.dot(x, current, 4.7, BG)
        self.dot(x, current, 3.1, INK)
        self.text(34, base + 22, tr('chart_now', time=datetime.fromtimestamp(now).strftime('%H:%M')), 12.5, SUB, True)
        right_label = tr('chart_reset', when=date_label(reset)) if reset else tr('chart_reset_unknown')
        self.text(self.r, base + 22, right_label, 12.5, INK, True, 1)

    def compact(self, b, now, y):
        color = TINT[forecast(b, now, self.rows, self.history)[1]]
        blocker = longer_blocker(b, self.rows)
        self.text(34, y + 15, window(b['period']), 13, SUB, True)
        self.text(136, y + 16, percent(b['left']), 17, color if b['left'] else TINT['red'], True, 1)
        self.bar(149, y + 7, self.r - 149 - 160, 7, b, now, SUB if blocker else color)
        if blocker:
            reset = tr('compact_blocked')
        elif is_idle(b, now):
            reset = tr('compact_inactive')
        elif b['reset']:
            reset = tr('chart_reset', when=date_label(b['reset']))
        else:
            reset = tr('compact_no_reset')
        self.text(self.r, y + 15, reset, 12.5, INK, True, 1, 152)
        self.prediction(b, now, y + 37)

    def dashboard(self, state, now, busy, names, fill=0, paint=True):
        y = 5
        for name in names:
            item = state[name]
            sample = latest(item)
            ok = valid(item, now)
            if name in busy:
                status = tr('status_fetching')
            elif ok:
                status = tr('status_read', time=datetime.fromtimestamp(sample['at']).strftime('%H:%M'))
            elif sample['at']:
                status = tr('status_last', time=datetime.fromtimestamp(sample['at']).strftime('%d.%m, %H:%M'))
            else:
                status = tr('status_disconnected')
            rows = sorted(sample['rows'], key=lambda b: -b['period'])
            self.rows = rows
            self.history = item['history']
            groups = list(dict.fromkeys(r['group'] for r in rows))
            agy = name == 'Antigravity'
            if not ok:
                h = 104 if rows else 87
            else:
                h = 53 + sum(self.chart_height + 66 if r['period'] == WEEK else 52 for r in rows) + 13 * (len(groups) - 1)
            base = h
            h = max(h, fill)
            extra = h - base
            expand = 0 if agy else min(215, max(0, extra - (234 if extra >= 245 else 143)))
            if paint:
                color = ACCENTS[name]
                self.card(y, h, name, status, ok)
                if not ok:
                    msg = item.get('error', tr('msg_fetching') if name in busy else tr('msg_expired'))
                    self.text(34, y + 65, msg, 14, SUB, True, limit=self.r - 35)
                    if rows:
                        summary = '    '.join(
                            (group_label(r['group']) + ' ' + window(r['period']) + ' ' + percent(r['left'])).strip()
                            for r in rows
                        )
                        self.text(34, y + 87, tr('prev_reading', summary=summary), 12, SOFT, limit=self.r - 35)
                else:
                    left = 185 if agy else 148
                    self.rect(left, y + 17, 53, 22, 9, color, .12)
                    self.text(left + 26, y + 32, window(rows[0]['period']), 12, color, True, .5)
                    by = y + 49
                    for i, group in enumerate(groups):
                        if i:
                            self.line(34, by, self.r, by, '#384054')
                            by += 13
                        for b in rows:
                            if b['group'] != group:
                                continue
                            if b['period'] == WEEK:
                                self.projection(b, now, by, self.chart_height + expand)
                                by += self.chart_height + expand + 66
                            else:
                                self.compact(b, now, by)
                                by += 52
                base += expand
                if ok and h - base >= 88:
                    self.line(34, y + base, self.r, y + base, '#384054')
                    self.text(34, y + base + 23, tr('weekly_pace'), 14, INK, True)
                    weekly = [r for r in rows if r['period'] == WEEK]
                    for index, b in enumerate(weekly):
                        ideal, projected, end = pace(b, now, rows, self.history)
                        color = TINT[tone(projected, end)]
                        if ideal is None:
                            continue
                        yy = y + base + 47 + index * 50
                        prefix = (group_label(b['group']) + '   ·   ') if b['group'] else ''
                        label = prefix + tr('time_elapsed', pct=percent(100 - ideal))
                        self.text(34, yy, label, 13, SUB, True)
                        self.text(self.r, yy, tr('used_pct', pct=percent(100 - b['left'])), 13, color, True, 1)
                        self.rect(34, yy + 11, self.r - 34, 6, 3, '#394355')
                        self.rect(34, yy + 11, max(1, (self.r - 34) * (100 - ideal) / 100), 6, 3, SUB)
                        self.rect(34, yy + 20, max(1, (self.r - 34) * (100 - b['left']) / 100), 5, 3, color)
                    if 138 <= h - base and extra < 245 and len(weekly) == 1:
                        self.text(34, y + h - 22, tr('pace_footer'), 12.5, SUB)
            y += h + 11
        return y - 6

    def chart(self, points, y, now, span, color):
        x, w, h = 34, self.r - 34, 64
        start = now - span
        self.rect(x, y, w, h, 7, BG, .48)
        for val in (25, 50, 75):
            self.line(x, y + h * val / 100, self.r, y + h * val / 100, SOFT, .16)
        pts = [(x + w * (t - start) / span, y + h * (100 - left) / 100) for t, left in points if start <= t <= now]
        if len(pts) > 1:
            grad = cairo.LinearGradient(0, y, 0, y + h)
            grad.add_color_stop_rgba(0, *rgba(color, .26))
            grad.add_color_stop_rgba(1, *rgba(color, .01))
            c = self.c
            c.move_to(pts[0][0], y + h)
            for px, py in pts:
                c.line_to(px, py)
            c.line_to(pts[-1][0], y + h)
            c.close_path()
            c.set_source(grad)
            c.fill()
            c.set_line_width(2)
            for px, py in pts:
                c.line_to(px, py)
            self.color(color)
            c.stroke()
        if pts:
            self.dot(*pts[-1], 4, color)
        if len(pts) < 2 or pts[-1][0] - pts[0][0] < 3:
            self.text(x + w / 2, y + 36, tr('chart_collecting'), 13, SUB, False, .5)
        for i in range(5):
            dt = datetime.fromtimestamp(start + i * span / 4)
            label = dt.strftime('%H:%M' if span == DAY else '%d.%m') if i < 4 else tr('chart_now_axis')
            self.text(x + i * w / 4, y + h + 17, label, 11.5, SUB, False, i / 4)

    def activity(self, state, now, events, limits, span, names):
        y = 5
        for name in names:
            item = state[name]
            rows = latest(item)['rows']
            color = ACCENTS[name]
            main = [b for b in rows if b['period'] == WEEK] or rows[:1]
            agy = name == 'Antigravity'
            h = 58 + 121 * len(main) + (0 if agy else 118) if main else 94
            status = tr('status_remaining') if valid(item, now) else tr('status_history')
            self.card(y, h, name, status, valid(item, now))
            by = y + 49
            if not main:
                self.text(34, by + 19, tr('no_limit_samples'), 14, SUB)
            for b in main:
                pts = series(name, item['history'], b, limits)
                prefix = (group_label(b['group']) + '  ·  ') if b['group'] else ''
                self.text(34, by + 12, prefix + window(b['period']), 13.5, SUB, True)
                self.text(self.r, by + 12, percent(b['left']), 15, color, True, 1)
                self.chart(pts, by + 23, now, span, color)
                by += 121
            if main and not agy:
                self.line(34, by, self.r, by, '#354052')
                counts = [0] * (24 if span == DAY else 28)
                cached = 0
                for provider, t, n, cache in events:
                    if provider == name and now - span <= t <= now:
                        counts[min(len(counts) - 1, int((t - now + span) / span * len(counts)))] += n
                        cached += cache
                total = sum(counts)
                self.text(34, by + 25, tr('local_tokens'), 14, INK, True)
                self.text(self.r, by + 25, f'{total:,}'.replace(',', ' '), 16, INK, True, 1)
                step = (self.r - 34) / len(counts)
                for i, n in enumerate(counts):
                    height = max(2, 42 * n / max(1, max(counts)))
                    self.rect(34 + step * i, by + 79 - height, step - 3, height, 2, color, 1 if n else .2)
                if total:
                    label = tr('cache_read_pct', pct=f'{cached / total:.0%}')
                else:
                    label = tr('no_local_events')
                self.text(34, by + 101, label, 12, SUB)
                self.text(self.r, by + 101, tr('bar_every_hour' if span == DAY else 'bar_every_6h'), 12, SUB, False, 1)
            y += h + 11
        return y
