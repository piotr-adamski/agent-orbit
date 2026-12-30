import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo
from i18n import set_lang
from monitor import CODES, DAY, _prior_rate, is_idle, pace, forecast, valid, series, tone, weekly_badges
from providers import WEEK, SESSION, Unavailable, antigravity_rows, bucket, claude_rows, reset_time, resolve_bin


class Quotas(unittest.TestCase):
    def setUp(self):
        set_lang('en')

    def tearDown(self):
        set_lang(None)

    def test_colors(self):
        for n, expected in [(100, 'blue'), (20.1, 'blue'), (20, 'green'), (19, 'green'),
                            (10, 'green'), (9.9, 'orange'), (9, 'orange'), (0, 'orange'), (None, 'muted')]:
            self.assertEqual(tone(n, None), expected)
        self.assertEqual(tone(0, 2100000), 'red')
        now = 2000000
        rows = [bucket('Gemini', WEEK, 60, now + WEEK / 2),
                bucket('Claude and GPT', WEEK, 40, now + WEEK / 2),
                bucket('Gemini', SESSION, 0, now + 600)]
        self.assertEqual(weekly_badges('Antigravity', rows, now),
                         [('AG', '60%', 'blue'), ('AC', '40%', 'red')])
        self.assertEqual(weekly_badges('Antigravity', rows[:2], now)[0][-1], 'green')
        self.assertEqual(weekly_badges('Claude', [], now), [('Cl', '—', 'muted')])
        self.assertEqual(CODES['Claude and GPT'], 'AC')
        self.assertEqual(CODES['Claude i GPT'], 'AC')

    def test_pace(self):
        for length in (WEEK, SESSION):
            now = 2000000
            for remaining, expected in ((70, 40), (50, 0), (20, 0), (0, 0), (100, 100)):
                row = bucket('', length, remaining, now + length / 2)
                ideal, projected, exhausted = pace(row, now)
                self.assertEqual((ideal, projected), (50, expected))
                if remaining == 20:
                    self.assertEqual(exhausted, now + length / 8)
                if remaining == 0:
                    self.assertEqual(forecast(row, now)[1], 'red')
            self.assertIsNone(pace(bucket('', length, 95, now + length - 2), now)[1])
            self.assertIsNone(pace(bucket('', length, 95, None), now)[1])

    def test_short_limit_blocks_only_the_same_pool(self):
        now = 2000000
        weekly = bucket('Claude and GPT', WEEK, 50, now + WEEK - 7200)
        hourly = bucket('Claude and GPT', SESSION, 0, now + 10800)
        self.assertEqual(pace(weekly, now, [hourly])[2], now + 10800 + DAY)
        self.assertEqual(pace(weekly, now, [dict(hourly, group='Gemini')])[2], now + DAY)

    def test_early_period_diurnal_stabilization(self):
        now = 2000000
        reset = now + WEEK - int(4.8 * 3600)
        row = bucket('Gemini', WEEK, 94, reset)
        _, proj, end = pace(row, now)
        self.assertIsNone(end)
        self.assertIsNotNone(proj)
        self.assertGreater(proj, 20)
        prev_reset = reset - WEEK
        history = [
            {'at': prev_reset - 3 * DAY, 'rows': [bucket('Gemini', WEEK, 90, prev_reset)]},
            {'at': prev_reset - DAY, 'rows': [bucket('Gemini', WEEK, 70, prev_reset)]},
            {'at': now, 'rows': [row]},
        ]
        _, proj_h, end_h = pace(row, now, [row], history)
        self.assertIsNone(end_h)
        self.assertEqual(tone(proj_h, end_h), 'blue')
        burst = bucket('Gemini', WEEK, 50, now + WEEK - 7200)
        _, proj_b, end_b = pace(burst, now)
        self.assertEqual(proj_b, 0)
        self.assertIsNotNone(end_b)
        self.assertEqual(tone(proj_b, end_b), 'red')

    def test_mid_period_quota_jump_and_noise(self):
        now = 2000000
        reset = now + 4 * DAY
        history_jump = [
            {'at': now - 2 * DAY, 'rows': [bucket('', WEEK, 70, reset)]},
            {'at': now - DAY, 'rows': [bucket('', WEEK, 37, reset)]},
            {'at': now - 600, 'rows': [bucket('', WEEK, 89, reset)]},
            {'at': now, 'rows': [bucket('', WEEK, 89, reset)]},
        ]
        row = bucket('', WEEK, 89, reset)
        msg, tn = forecast(row, now, [row], history_jump)
        self.assertIsNone(pace(row, now, [row], history_jump)[1])
        self.assertIn('limit changed', msg)
        self.assertEqual(tn, 'muted')
        t_later = now + 7200
        row_later = bucket('', WEEK, 84, reset)
        history_later = history_jump + [{'at': t_later, 'rows': [row_later]}]
        _, proj_later, _ = pace(row_later, t_later, [row_later], history_later)
        self.assertIsNotNone(proj_later)
        self.assertLess(proj_later, 75)
        history_noise = [
            {'at': now - 2 * DAY, 'rows': [bucket('', WEEK, 70, reset)]},
            {'at': now - 1 * DAY, 'rows': [bucket('', WEEK, 60, reset)]},
            {'at': now - 1200, 'rows': [bucket('', WEEK, 61, reset)]},
            {'at': now, 'rows': [bucket('', WEEK, 60, reset)]},
        ]
        row_noise = bucket('', WEEK, 60, reset)
        self.assertEqual(pace(row_noise, now, [row_noise], history_noise),
                         pace(row_noise, now, [row_noise], []))

    def test_reset_jitter_and_clock_skew(self):
        now = 2000000
        b = bucket('', WEEK, 72, now + 1000)
        history = [
            {'at': now - 300, 'rows': [bucket('', WEEK, 74, now + 1001)]},
            {'at': now, 'rows': [b]},
        ]
        self.assertEqual(series('Codex', history, b, {(now + 999, now - 600): 75}),
                         [(now - 600, 75), (now - 300, 74), (now, 72)])
        w_skew = bucket('', WEEK, 100, now + WEEK + 1800)
        s_skew = bucket('', SESSION, 100, now + SESSION + 120)
        self.assertEqual(pace(w_skew, now)[0], 100.0)
        self.assertEqual(pace(s_skew, now)[0], 100.0)

    def test_blocked_and_idle_short_buckets(self):
        now = 2000000
        weekly_empty = bucket('Claude and GPT', WEEK, 0, now + 2 * DAY)
        hourly_disabled = bucket('Claude and GPT', SESSION, 100, None)
        msg, tn = forecast(hourly_disabled, now, [weekly_empty, hourly_disabled])
        self.assertIn('Blocked by 7 days limit', msg)
        self.assertEqual(tn, 'muted')
        idle_msg, idle_tn = forecast(bucket('', SESSION, 100, None), now)
        self.assertIn('Session inactive', idle_msg)
        self.assertEqual(idle_tn, 'muted')

    def test_resets(self):
        zone = ZoneInfo('Europe/Warsaw')
        now = datetime(2026, 12, 30, 22, 10, tzinfo=zone).timestamp()
        pane = """  Current session
    31% used
  Resets 1:15am (Europe/Warsaw) · 1h of 5h
  Current week (all models)
    81% used
  Resets Jan 2, 1pm (Europe/Warsaw) · day 5 of 7
  Usage credits
"""
        self.assertEqual(claude_rows(pane, now), [
            bucket('', SESSION, 69, datetime(2026, 12, 31, 1, 15, tzinfo=zone).timestamp()),
            bucket('', WEEK, 19, datetime(2027, 1, 2, 13, tzinfo=zone).timestamp())])
        self.assertIsNone(reset_time('No active session', now))

    def test_reset_time_year_rollover(self):
        zone = ZoneInfo('Europe/Warsaw')
        now_jan1 = datetime(2027, 1, 1, 0, 10, tzinfo=zone).timestamp()
        ts = reset_time('Resets Dec 31, 11pm (Europe/Warsaw)', now_jan1)
        self.assertEqual(ts, datetime(2026, 12, 31, 23, 0, tzinfo=zone).timestamp())

    def test_annotated_claude_headers(self):
        zone = ZoneInfo('Europe/Warsaw')
        now = datetime(2026, 12, 22, 8, 45, tzinfo=zone).timestamp()
        pane = """  Current session · 2x
    12% used
  Resets 1:20pm (Europe/Warsaw)
  Current week (all models) · Up to 2x
    0% used
  Resets Dec 22, 10pm (Europe/Warsaw)
  Current week (Fable)
    55% used
  Resets Dec 23, 8pm (Europe/Warsaw)
  Usage credits · promo
    20% used
"""
        self.assertEqual(claude_rows(pane, now), [
            bucket('', SESSION, 88, datetime(2026, 12, 22, 13, 20, tzinfo=zone).timestamp()),
            bucket('', WEEK, 100, datetime(2026, 12, 22, 22, 0, tzinfo=zone).timestamp())])
        boundary_pane = """  Current week (all models) · Up to 2x
  Current week (Fable) · 2x
    55% used
  Usage credits · promo
    20% used
  Current week · 2x
    25% used
  Resets Dec 22, 10pm (Europe/Warsaw)
"""
        self.assertEqual(claude_rows(boundary_pane, now), [
            bucket('', WEEK, 75, datetime(2026, 12, 22, 22, 0, tzinfo=zone).timestamp())])
        self.assertEqual(claude_rows("""  Current session note
    90% used
  Current week (all models) extra
    40% used
""", now), [])

    def test_antigravity_fraction_clamping(self):
        data = {
            'command': {
                'data': {
                    'groups': [
                        {
                            'name': 'Gemini Models',
                            'buckets': [
                                {'name': 'Weekly Limit Remaining', 'remaining_fraction': 1.0001413822174072, 'reset_time': '2026-12-25T16:48:33Z'},
                                {'name': 'Five Hour Limit Remaining', 'remaining_fraction': 1.0085328817367554, 'reset_time': '2026-12-25T00:47:52Z'},
                            ],
                        },
                        {
                            'name': 'Claude and GPT models',
                            'buckets': [
                                {'name': 'Weekly Limit Remaining', 'remaining_fraction': -0.004, 'reset_time': '2026-12-27T20:06:41Z'},
                                {'name': 'Five Hour Limit Remaining', 'disabled': True, 'remaining_fraction': 1},
                            ],
                        },
                    ],
                },
            },
        }
        self.assertEqual(antigravity_rows(data), [
            bucket('Gemini', WEEK, 100, datetime.fromisoformat('2026-12-25T16:48:33Z').timestamp()),
            bucket('Gemini', SESSION, 100, datetime.fromisoformat('2026-12-25T00:47:52Z').timestamp()),
            bucket('Claude and GPT', WEEK, 0, datetime.fromisoformat('2026-12-27T20:06:41Z').timestamp()),
            bucket('Claude and GPT', SESSION, 100, None),
        ])

    def test_expiry_and_isolation(self):
        b = bucket('first', WEEK, 72, 2000)
        history = [{'at': 1900, 'rows': [b, dict(b, group='other', left=23), dict(b, period=SESSION, left=94)]}]
        self.assertEqual(series('Antigravity', history, b, {}), [(1900, 72)])
        self.assertTrue(valid({'history': history}, 1950))
        self.assertFalse(valid({'history': history}, 2000))
        self.assertFalse(valid({'history': history, 'error': 'timeout'}, 1950))
        self.assertFalse(valid({'history': []}, 1950))

    def test_i18n_en_and_pl(self):
        now = 2000000
        row = bucket('', WEEK, 89, now + 4 * DAY)
        set_lang('en')
        msg_en, _ = forecast(row, now)
        self.assertIn('left at reset', msg_en)
        self.assertIn('.', msg_en)
        set_lang('pl')
        msg_pl, _ = forecast(row, now)
        self.assertIn('przy odnowieniu zostanie', msg_pl)
        self.assertIn(',', msg_pl)

    def test_resolve_bin_override_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'fake-cli'
            exe.write_text('#!/bin/sh\nexit 0\n')
            exe.chmod(0o755)
            with mock.patch.dict(os.environ, {'ORBIT_CODEX_BIN': str(exe)}):
                self.assertEqual(resolve_bin('codex', 'ORBIT_CODEX_BIN'), str(exe))
            with mock.patch.dict(os.environ, {'ORBIT_CODEX_BIN': str(Path(tmp) / 'missing-cli')}):
                with self.assertRaises(Unavailable):
                    resolve_bin('codex', 'ORBIT_CODEX_BIN')

    def test_early_period_small_usage_and_heavy_prior_no_false_alarm(self):
        now = 2000000
        # Codex-like 1% used in 2.4h -> warmup (start of period), not limit changed or red
        early_reset = now + WEEK - int(2.4 * 3600)
        early_row = bucket('', WEEK, 99, early_reset)
        msg, tn = forecast(early_row, now, [early_row])
        self.assertIsNone(pace(early_row, now, [early_row])[1])
        self.assertIn('start of period', msg)
        self.assertNotIn('limit changed', msg)
        self.assertEqual(tn, 'muted')

        # Heavy prior history: 2-day 40% segment + short 1-day 34% burst + 0% plateau tail
        prev_r1 = now - 8 * DAY
        prev_r2 = now - 4 * DAY
        prev_r3 = now - DAY
        history = [
            {'at': prev_r1 - 4 * DAY, 'rows': [bucket('', WEEK, 100, prev_r1)]},
            {'at': prev_r1 - 2 * DAY, 'rows': [bucket('', WEEK, 0, prev_r1)]},
            {'at': prev_r1 - 100, 'rows': [bucket('', WEEK, 0, prev_r1)]},
            {'at': prev_r2 - 3 * DAY, 'rows': [bucket('', WEEK, 100, prev_r2)]},
            {'at': prev_r2 - DAY, 'rows': [bucket('', WEEK, 60, prev_r2)]},
            {'at': prev_r3 - DAY, 'rows': [bucket('', WEEK, 100, prev_r3)]},
            {'at': prev_r3 - 100, 'rows': [bucket('', WEEK, 66, prev_r3)]},
        ]
        # 1-day segment is excluded (<48h), and 0% plateau tail is excluded from dt
        pts = [(h['at'], h['rows'][0]['left'], h['rows'][0]['reset']) for h in history]
        prior = _prior_rate(pts, now + WEEK, WEEK)
        self.assertIsNotNone(prior)
        self.assertAlmostEqual(prior * DAY, (100.0 + 40.0) / 4.0, places=3)

        # 1% used in 6h with heavy prior -> blue >50%
        r6 = now + WEEK - 6 * 3600
        row6 = bucket('', WEEK, 99, r6)
        _, proj6, end6 = pace(row6, now, [row6], history + [{'at': now, 'rows': [row6]}])
        self.assertIsNone(end6)
        self.assertIsNotNone(proj6)
        self.assertGreater(proj6, 50)
        self.assertEqual(tone(proj6, end6), 'blue')

        # Claude-like 4% used in 13.4h with heavy prior -> blue >40%
        r13 = now + WEEK - int(13.4 * 3600)
        row13 = bucket('', WEEK, 96, r13)
        _, proj13, end13 = pace(row13, now, [row13], history + [{'at': now, 'rows': [row13]}])
        self.assertIsNone(end13)
        self.assertIsNotNone(proj13)
        self.assertGreater(proj13, 40)
        self.assertEqual(tone(proj13, end13), 'blue')

        # Real burst: 20% used in 12h -> red exhaustion before reset
        r_burst = now + WEEK - 12 * 3600
        row_burst = bucket('', WEEK, 80, r_burst)
        _, proj_b, end_b = pace(row_burst, now, [row_burst], history + [{'at': now, 'rows': [row_burst]}])
        self.assertEqual(proj_b, 0)
        self.assertIsNotNone(end_b)
        self.assertEqual(tone(proj_b, end_b), 'red')

    def test_near_reset_exhaustion_deadband(self):
        now = 2000000
        # Weekly: 1% left, 2h remaining -> raw exhaustion ~19 min before reset (<30 min deadband)
        weekly = bucket('', WEEK, 1.0, now + 2 * 3600)
        _, proj_w, end_w = pace(weekly, now)
        self.assertEqual(proj_w, 0)
        self.assertIsNone(end_w)
        self.assertEqual(tone(proj_w, end_w), 'orange')
        # Session 5h: 2% left, 10m remaining -> raw exhaustion ~4 min before reset (<5 min deadband)
        session = bucket('', SESSION, 2.0, now + 600)
        _, proj_s, end_s = pace(session, now)
        self.assertEqual(proj_s, 0)
        self.assertIsNone(end_s)
        self.assertEqual(tone(proj_s, end_s), 'orange')

    def test_reset_time_with_explicit_year_and_at(self):
        zone = ZoneInfo('Europe/Warsaw')
        now = datetime(2026, 12, 30, 11, 20, tzinfo=zone).timestamp()
        self.assertEqual(
            reset_time('Resets Jan 5, 2027, 10pm (Europe/Warsaw) · day 1 of 7', now),
            datetime(2027, 1, 5, 22, 0, tzinfo=zone).timestamp(),
        )
        self.assertEqual(
            reset_time('Resets Jan 5, 2027 at 10pm (Europe/Warsaw)', now),
            datetime(2027, 1, 5, 22, 0, tzinfo=zone).timestamp(),
        )
        self.assertEqual(
            reset_time('Resets Feb 29, 2028, 10am (Europe/Warsaw)', now),
            datetime(2028, 2, 29, 10, 0, tzinfo=zone).timestamp(),
        )

    def test_idle_drifting_five_hour_session(self):
        now = 2000000
        idle_row = bucket('Gemini', SESSION, 100.0, now + SESSION - 5)
        self.assertTrue(is_idle(idle_row, now))
        msg, tn = forecast(idle_row, now)
        self.assertIn('Session inactive', msg)
        self.assertEqual(tn, 'muted')
        active_row = bucket('Gemini', SESSION, 99.93, now + SESSION - 120)
        self.assertFalse(is_idle(active_row, now))
