#!/usr/bin/python3
import os
import json
import sys
import time
import threading
from datetime import datetime
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, Gio, GLib
from i18n import group_label, tr
from indicator import Indicator
from layout import Board
from monitor import (Activity, ROOT, STATE, NAMES, INTERVAL, DAY, WEEK, fetch, latest, update,
                     read, valid, percent, window, forecast, weekly_badges, CODES)

APP = 'io.github.piotr_adamski.AgentOrbit'
ICON = str(ROOT / 'assets' / 'orbit.svg')
PREFS = STATE / 'layout.json'
CSS = b"""
window, headerbar, scrolledwindow, viewport, drawingarea {background:#10141d; color:#f0f4fc;}
headerbar {padding: 4px 15px; border:none; min-height:48px; box-shadow:none;}
headerbar .brand {font: 900 22px Lato; color:#f3f6ff;}
headerbar button, .range button {background:transparent; color:#aab7cc; border:0; border-radius:12px;
 box-shadow:none; text-shadow:none; min-height:30px; min-width:30px; padding: 2px; margin:0;}
headerbar button:hover,.range button:hover {background:#2c3649; color:white;}
headerbar button:disabled {color:#576987}
.tabs, .range {background:#1d2636;border-radius:12px;padding:3px;}
.tabs button, .range button {font:bold 14px Lato;padding:0 12px; min-height:29px; border-radius:9px;}
.tabs button:checked, .range button:checked {background:#39465b;color:white;}
.footer {color:#a7b5ca;font:13px Lato;padding:1px 17px 12px;}
scrollbar {background:transparent;}
scrollbar slider {background:#414d63;border:none;min-width:5px;}
popover, popover.background, .prefs {background:#1b2230;color:#e0e8f4;font:14px Lato;}
.prefs button {background:#2b374d;color:#eef4fd;border:none;box-shadow:none;text-shadow:none;
 min-width:28px; min-height:28px;padding:2px 6px;border-radius:8px;}
.prefs button:hover {background:#465372;}
.prefs button:checked {background:#3d6c77;color:white;}
.prefs button:disabled {color:#738198;}
tooltip {font:14px Lato;}
"""


class Panel(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='Orbit')
        self.set_icon_from_file(ICON)
        self.set_role('orbit')
        self.set_position(Gtk.WindowPosition.CENTER)
        self.connect('delete-event', lambda *_: self.hide_on_delete())
        self.connect('key-press-event', self.key)
        self.page = 0
        self.span = DAY
        layout = json.loads(PREFS.read_text()) if PREFS.exists() else {'order': list(NAMES), 'cols': 1}
        self.order = layout['order']
        self.cols = layout['cols']
        self.drag = None
        self.target = None
        self.cells = {}
        header = Gtk.HeaderBar(show_close_button=False)
        self.set_titlebar(header)
        brand = Gtk.Box(spacing=8)
        brand.pack_start(Gtk.Image.new_from_file(ICON), False, False, 0)
        brand.get_children()[0].set_from_pixbuf(self.get_icon().scale_simple(32, 32, 2))
        title = Gtk.Label(label='Orbit')
        title.get_style_context().add_class('brand')
        brand.pack_start(title, False, False, 0)
        header.pack_start(brand)
        tabs = Gtk.Box()
        tabs.get_style_context().add_class('tabs')
        self.tabs = []
        for i, label in enumerate((tr('tab_limits'), tr('tab_activity'))):
            button = Gtk.ToggleButton(label=label)
            button.connect('clicked', self.select, i)
            tabs.add(button)
            self.tabs.append(button)
        header.set_custom_title(tabs)
        for icon, tip, action in [('window-close-symbolic', tr('tip_close'), self.hide),
                                  ('window-minimize-symbolic', tr('tip_minimize'), self.hide),
                                  ('view-refresh-symbolic', tr('tip_refresh'), app.refresh)]:
            button = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
            button.set_tooltip_text(tip)
            button.connect('clicked', lambda _, f=action: f())
            header.pack_end(button)
            if icon == 'window-minimize-symbolic':
                self.minimize_button = button
        self.reload = button
        self.layout_button = Gtk.MenuButton()
        self.layout_button.add(Gtk.Image.new_from_icon_name('view-grid-symbolic', Gtk.IconSize.BUTTON))
        self.layout_button.set_tooltip_text(tr('tip_layout'))
        header.pack_end(self.layout_button)
        self.pop = Gtk.Popover.new(self.layout_button)
        self.layout_button.set_popover(self.pop)
        self.build_options()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(box)
        self.range = Gtk.Box(halign=Gtk.Align.CENTER, margin_bottom=8)
        self.range.get_style_context().add_class('range')
        self.range.set_no_show_all(True)
        self.spans = []
        for s, label in ((DAY, tr('range_24h')), (WEEK, tr('range_7d'))):
            b = Gtk.ToggleButton(label=label)
            b.connect('clicked', self.period, s)
            self.range.add(b)
            self.spans.append(b)
        for b in self.spans:
            b.show()
        box.pack_start(self.range, False, False, 0)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        box.pack_start(self.scroll, True, True, 0)
        self.area = Gtk.DrawingArea()
        self.area.connect('draw', self.draw_body)
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                             Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.area.connect('button-press-event', self.press)
        self.area.connect('motion-notify-event', self.motion)
        self.area.connect('button-release-event', self.release)
        self.area.set_has_tooltip(True)
        self.area.connect('query-tooltip', self.tooltip)
        self.scroll.add(self.area)
        self.footer = Gtk.Box()
        self.footer.get_style_context().add_class('footer')
        self.legend = Gtk.Label()
        self.footer.pack_start(self.legend, False, False, 0)
        self.timer = Gtk.Label()
        self.footer.pack_end(self.timer, False, False, 0)
        box.pack_end(self.footer, False, False, 0)
        self.set_size_request(462, 320)
        self.set_default_size(*self.dimensions())
        self.tabs[0].set_active(True)
        self.spans[0].set_active(True)
        self.sync()

    def dimensions(self):
        screen = Gdk.Display.get_default()
        monitor = (screen.get_monitor_at_window(self.get_window()) if self.get_window()
                   else screen.get_primary_monitor() or screen.get_monitor(0))
        bounds = monitor.get_workarea()
        width = self.cols * 496 - 18 * (self.cols - 1)
        pair = 698 if self.page else 468 if self.order[2] == 'Antigravity' else 707 if self.order[2] == 'Codex' else 655
        height = (920, pair, 466 if not self.page else 386)[self.cols - 1]
        return min(width, bounds.width - 38), min(height, bounds.height - 100)

    def build_options(self):
        if self.pop.get_child():
            self.pop.get_child().destroy()
        prefs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9, margin=14)
        prefs.get_style_context().add_class('prefs')
        self.pop.add(prefs)
        prefs.add(Gtk.Label(label=tr('layout_title'), xalign=0))
        choices = Gtk.Box(spacing=5)
        prefs.add(choices)
        for n, label in ((1, tr('layout_vertical')), (3, tr('layout_horizontal')), (2, tr('layout_2cols'))):
            b = Gtk.ToggleButton(label=label)
            b.set_active(n == self.cols)
            b.connect('clicked', lambda _, cols=n: self.orient(cols))
            choices.add(b)
        prefs.add(Gtk.Separator())
        for i, name in enumerate(self.order):
            line = Gtk.Box(spacing=6)
            line.pack_start(Gtk.Label(label=name, xalign=0), True, True, 0)
            for step, icon, title in ((-1, 'go-up-symbolic', tr('tip_move_up')),
                                      (1, 'go-down-symbolic', tr('tip_move_down'))):
                b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
                b.set_sensitive(0 <= i + step < len(self.order))
                b.set_tooltip_text(title + ' · ' + name)
                b.connect('clicked', lambda _, src=i, dst=i + step: self.move_card(src, dst))
                line.add(b)
            prefs.add(line)
        prefs.show_all()

    def orient(self, cols):
        self.pop.popdown()
        self.cols = cols
        self.save_layout()
        self.resize(*self.dimensions())

    def move_card(self, src, dst):
        self.order.insert(dst, self.order.pop(src))
        self.save_layout()
        if self.cols == 2:
            self.resize(*self.dimensions())

    def save_layout(self):
        STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = PREFS.with_suffix('.new')
        path.write_text(json.dumps({'order': self.order, 'cols': self.cols}))
        path.replace(PREFS)
        self.build_options()
        self.scroll.get_hadjustment().set_value(0)
        self.scroll.get_vadjustment().set_value(0)
        self.area.queue_draw()

    def hit(self, event, header=False):
        for name, (x, y, w, h) in self.cells.items():
            if x <= event.x < x + w and y <= event.y < y + (46 if header else h):
                return name

    def tooltip(self, widget, x, y, keyboard, tooltip):
        if not self.drag and any(l <= x < l + w and t <= y < t + 46 for l, t, w, h in self.cells.values()):
            tooltip.set_text(tr('tip_drag'))
            return True
        return False

    def press(self, widget, event):
        if event.button == 1:
            self.drag = self.hit(event, True)
            if self.drag:
                self.target = self.drag
                widget.queue_draw()
                return True

    def motion(self, widget, event):
        if self.drag:
            self.target = self.hit(event)
            widget.queue_draw()
        style = 'grabbing' if self.drag else 'grab' if self.hit(event, True) else 'default'
        widget.get_window().set_cursor(Gdk.Cursor.new_from_name(widget.get_display(), style))

    def release(self, widget, event):
        if event.button == 1 and self.drag:
            src, dst = self.drag, self.hit(event)
            self.drag = self.target = None
            widget.get_window().set_cursor(None)
            if dst and dst != src:
                self.move_card(self.order.index(src), self.order.index(dst))
            widget.queue_draw()
            return True

    def key(self, _, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.drag:
                self.drag = self.target = None
                self.area.queue_draw()
                return True
            self.hide()
        if event.state & Gdk.ModifierType.CONTROL_MASK and event.keyval == Gdk.KEY_r:
            self.get_application().refresh()
        if event.state & Gdk.ModifierType.CONTROL_MASK and event.keyval == Gdk.KEY_m:
            self.hide()
            return True

    def select(self, button, i):
        if not button.get_active() and self.page != i:
            return
        self.page = i
        for n, b in enumerate(self.tabs):
            b.set_active(n == i)
        self.range.set_visible(bool(i))
        if i:
            self.get_application().scan()
        if self.cols > 1 and self.get_visible():
            self.resize(*self.dimensions())
        self.scroll.get_vadjustment().set_value(0)
        self.sync()

    def period(self, button, span):
        if not button.get_active() and self.span != span:
            return
        self.span = span
        for n, b in zip((DAY, WEEK), self.spans):
            b.set_active(n == span)
        self.area.queue_draw()

    def sync(self):
        app = self.get_application()
        self.reload.set_sensitive(not app.busy)
        if self.page:
            self.legend.set_text(tr('legend_activity'))
            self.legend.set_tooltip_text(tr('legend_activity_tip'))
        else:
            self.legend.set_markup(tr('legend_limits'))
            self.legend.set_tooltip_text(tr('legend_limits_tip'))
        if app.busy:
            self.timer.set_text(tr('footer_refreshing'))
        else:
            self.timer.set_text(tr('footer_next_read', time=datetime.fromtimestamp(app.due).strftime('%H:%M')))
        self.area.queue_draw()

    def draw_body(self, widget, cr):
        app = self.get_application()
        board = Board(self, app)
        self.cells, h = board.draw(cr, widget.get_allocated_width(), time.time())
        if widget.get_size_request() != (board.min_width, h):
            GLib.idle_add(widget.set_size_request, board.min_width, h)
        return True


class Orbit(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP)
        self.data = read()
        self.busy = set()
        self.panel = None
        self.events = []
        self.limits = {}
        self.activity = Activity()
        self.scanning = False
        self.due = 0
        self.sent = {(name, b['group'], b['period'], b['reset'], 'empty' if not b['left'] else 'low')
                     for name in NAMES for b in latest(self.data[name])['rows'] if b['left'] <= 10}
        self.background = '--background' in sys.argv

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.tray = Indicator(self, ICON)
        self.refresh()
        GLib.timeout_add_seconds(10, self.tick)

    def do_activate(self):
        if self.background:
            self.background = False
        else:
            self.open_panel()

    def open_panel(self, token=None):
        if self.panel is None:
            self.panel = Panel(self)
        if token:
            self.panel.set_startup_id(token)
        self.panel.show_all()
        self.panel.sync()
        self.panel.present()

    def scan(self):
        if not self.scanning:
            self.scanning = True
            def load():
                try:
                    GLib.idle_add(self.scanned, *self.activity.scan())
                finally:
                    self.scanning = False
            threading.Thread(target=load, daemon=True).start()

    def scanned(self, events, limits):
        self.events, self.limits = events, limits
        if self.panel:
            self.panel.area.queue_draw()

    def refresh(self):
        if self.busy:
            return
        self.due = time.time() + INTERVAL
        self.busy = set(NAMES)
        self.sync()
        def query(name):
            GLib.idle_add(self.receive, name, fetch(name))
        for name in NAMES:
            threading.Thread(target=query, args=(name,), daemon=True).start()
        if self.panel and self.panel.page:
            self.scan()

    def receive(self, name, result):
        self.busy.remove(name)
        update(self.data, name, result)
        if 'rows' in result:
            for row in result['rows']:
                reset = row['reset']
                if reset and reset > time.time():
                    self.due = min(self.due, reset + 3)
                kind = 'empty' if not row['left'] else 'low' if row['left'] <= 10 else None
                key = (name, row['group'], row['period'], reset, kind)
                if kind and key not in self.sent and reset:
                    self.sent.add(key)
                    label = (' ' + group_label(row['group'])) if row['group'] else ''
                    note = Gio.Notification.new('Orbit · ' + name + label)
                    msg = forecast(row, time.time(), result['rows'], self.data[name]['history'])[0]
                    note.set_body(tr('notif_body', win=window(row['period']), left=percent(row['left']), msg=msg))
                    self.send_notification('limit-' + name + row['group'] + str(row['period']), note)
        self.sync()

    def sync(self):
        now = time.time()
        badges, descriptions = [], []
        for name in NAMES:
            item = self.data[name]
            if valid(item, now):
                rows = latest(item)['rows']
                for group in dict.fromkeys(r['group'] for r in rows):
                    code = CODES.get(group or name, 'A')
                    pool = {'AG': tr('tray_pool_ag'), 'AC': tr('tray_pool_ac')}.get(code, group_label(group))
                    label = name + (' · ' + pool if group else '')
                    info = [window(b['period']) + ' ' + percent(b['left'])
                            for b in sorted(rows, key=lambda b: -b['period']) if b['group'] == group]
                    descriptions.append(label + '     ' + '   /   '.join(info))
                badges.extend(weekly_badges(name, rows, now, item['history']))
            else:
                value = '…' if name in self.busy else '—'
                descriptions.append(name + '   ' + item.get('error', value))
                badges.extend(weekly_badges(name, [], now))
        self.tray.sync(badges, descriptions, bool(self.busy))
        if self.panel:
            self.panel.area.get_accessible().set_name('. '.join(descriptions))
            if self.panel.get_visible():
                self.panel.sync()

    def tick(self):
        if time.time() >= self.due:
            self.refresh()
        else:
            self.sync()
            if self.panel and self.panel.get_visible() and self.panel.page:
                self.scan()
        return True


if __name__ == '__main__':
    os.umask(0o077)
    GLib.set_prgname(APP)
    GLib.set_application_name('Orbit')
    sys.exit(Orbit().run([sys.argv[0]]))
