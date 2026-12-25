from i18n import tr
from panel import Canvas, ACCENTS, SUB
from monitor import DAY, WEEK, latest, series, valid


class Board:
    def __init__(self, panel, app):
        self.panel = panel
        self.app = app
        self.min_width = panel.cols * 456 - (panel.cols - 1) * 18

    def draw(self, cr, width, now):
        p, app = self.panel, self.app
        stride = (max(width, self.min_width) - 18) // p.cols
        w = stride + 18
        view = Canvas(cr, w)
        if p.cols == 1:
            view.chart_height = min(57, max(27, 57 + (p.scroll.get_allocated_height() - 852) // 4))
        cells = {}
        y = 0
        if not p.page:
            heights = [view.dashboard(app.data, now, app.busy, [n], paint=False) - 10 for n in p.order]
            fill = max(416, *heights) if p.cols == 3 else 0
        for i, name in enumerate(p.order):
            col = 0 if p.cols == 1 else i if p.cols == 3 else int(i == 2)
            x = col * stride
            top = 0 if col else y
            cr.save()
            cr.translate(x, top)
            if p.page:
                h = view.activity(app.data, now, app.events, app.limits, p.span, [name]) - 16
            else:
                target = fill
                if p.cols == 2 and col:
                    target = max(y - 11, heights[i])
                h = view.dashboard(app.data, now, app.busy, [name], target) - 10
                if target - heights[i] >= 245 and valid(app.data[name], now):
                    item = app.data[name]
                    b = next((r for r in latest(item)['rows'] if r['period'] == WEEK), None)
                    if b:
                        points = series(name, item['history'], b, app.limits)
                        view.text(34, h - 124, tr('remaining_24h'), 14, SUB, True)
                        view.chart(points, h - 107, now, DAY, ACCENTS[name])
            cells[name] = (x + 15, top + 5, w - 30, h)
            if p.drag and name in (p.drag, p.target):
                view.rect(15.5, 5.5, w - 31, h - 1, 18, '#8bdad9', .06 if name == p.drag else .18, stroke='#91e4df')
            cr.restore()
            y = max(y, top + h + 11)
        return cells, y - 1
