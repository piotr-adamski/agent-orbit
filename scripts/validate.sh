#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

bash -n scripts/*.sh
python3 -m py_compile src/agent_orbit/*.py tests/*.py
PYTHONPATH=src/agent_orbit python3 -m unittest discover -s tests -v

PYTHONPATH=src/agent_orbit python3 - <<'EOF'
import time
import cairo
from i18n import set_lang
from monitor import DAY, WEEK, NAMES
from panel import Canvas, brand, icon_path
from providers import SESSION, bucket

now = 1_798_000_000
data = {
    'Codex': {
        'history': [
            {'at': now - 2 * DAY, 'rows': [bucket('', WEEK, 80, now + 3 * DAY)]},
            {'at': now, 'rows': [bucket('', WEEK, 55, now + 3 * DAY)]},
        ]
    },
    'Claude': {
        'history': [
            {'at': now - 2 * DAY, 'rows': [bucket('', WEEK, 70, now + 4 * DAY), bucket('', SESSION, 90, now + 3600)]},
            {'at': now, 'rows': [bucket('', WEEK, 62, now + 4 * DAY), bucket('', SESSION, 84, now + 3600)]},
        ]
    },
    'Antigravity': {
        'history': [
            {'at': now, 'rows': [
                bucket('Gemini', WEEK, 94, now + WEEK - 4 * 3600),
                bucket('Gemini', SESSION, 95, now + 4 * 3600),
                bucket('Claude and GPT', WEEK, 0, now + 2 * DAY),
                bucket('Claude and GPT', SESSION, 100, None),
            ]},
        ]
    },
}

for name in NAMES:
    path = icon_path(name)
    pix = brand(name, 28)
    assert pix.get_width() > 0 and pix.get_height() > 0, f'Invalid icon: {path}'

for lang in ('en', 'pl'):
    set_lang(lang)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 500, 1200)
    cr = cairo.Context(surf)
    canvas = Canvas(cr, 500)
    h1 = canvas.dashboard(data, now, set(), list(NAMES))
    h2 = canvas.activity(data, now, [], {}, DAY, list(NAMES))
    assert h1 > 0 and h2 > 0, f'Render failed for {lang}'
    print(f'Cairo offscreen render OK ({lang}): dashboard={h1}px activity={h2}px')
EOF
