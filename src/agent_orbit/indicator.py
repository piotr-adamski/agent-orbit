"""GNOME AppIndicator: StatusNotifierItem activation plus a native DBusMenu."""
import gi
import cairo
from pathlib import Path
from time import monotonic_ns
from i18n import tr
from panel import Canvas, TINT
gi.require_version('Dbusmenu', '0.4')
from gi.repository import Dbusmenu, Gio, GLib

PATH = '/StatusNotifierItem'
MENU = '/StatusNotifierMenu'
IFACE = 'org.kde.StatusNotifierItem'
WATCHER = 'org.kde.StatusNotifierWatcher'
XML = """
<node><interface name="org.kde.StatusNotifierItem">
  <method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="ProvideXdgActivationToken"><arg type="s" direction="in"/></method>
  <property name="Id" type="s" access="read"/>
  <property name="Category" type="s" access="read"/>
  <property name="Title" type="s" access="read"/>
  <property name="IconName" type="s" access="read"/>
  <property name="Status" type="s" access="read"/>
  <property name="Menu" type="o" access="read"/>
  <property name="ItemIsMenu" type="b" access="read"/>
  <property name="IconAccessibleDesc" type="s" access="read"/>
  <signal name="NewIcon"/>
</interface></node>
"""


class Indicator:
    def __init__(self, app, icon):
        self.app = app
        self.bus = app.get_dbus_connection()
        self.token = None
        self.props = {k: GLib.Variant('s', v) for k, v in {
            'Id': 'agent-orbit', 'Category': 'ApplicationStatus', 'Title': tr('tray_title'),
            'IconName': icon, 'Status': 'Active', 'IconAccessibleDesc': 'Orbit'
        }.items()}
        self.badges = []
        self.directory = Path(GLib.get_user_runtime_dir()) / 'agent-orbit'
        self.directory.mkdir(mode=0o700, exist_ok=True)
        self.props['Menu'] = GLib.Variant('o', MENU)
        self.props['ItemIsMenu'] = GLib.Variant('b', False)
        self.server = Dbusmenu.Server.new(MENU)
        self.root = Dbusmenu.Menuitem.new()
        self.server.set_root(self.root)
        self.entry(tr('tray_open'), app.open_panel)
        self.entry()
        self.entry(tr('tray_bar_header'))
        self.details = []
        self.entry()
        self.entry(tr('tray_color_header'))
        self.entry(tr('tray_color_row1'))
        self.entry(tr('tray_color_row2'))
        self.entry()
        self.refresh = self.entry(tr('tray_refresh'), app.refresh)
        self.entry(tr('tray_quit'), app.quit)
        info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
        self.bus.register_object(PATH, info, self.activate, lambda c, s, p, i, key: self.props[key], None)
        self.watch = Gio.bus_watch_name_on_connection(self.bus, WATCHER, Gio.BusNameWatcherFlags.NONE, self.register, None)

    def register(self, bus, name, owner):
        bus.call(owner, '/StatusNotifierWatcher', WATCHER, 'RegisterStatusNotifierItem',
                 GLib.Variant('(s)', (PATH,)), None, Gio.DBusCallFlags.NONE, 5000, None,
                 lambda conn, res: conn.call_finish(res))

    def activate(self, bus, sender, path, iface, method, args, reply):
        if method == 'ProvideXdgActivationToken':
            self.token = args.unpack()[0]
        else:
            self.app.open_panel(self.token)
            self.token = None
        reply.return_value(None)

    def entry(self, label=None, callback=None, index=None):
        item = Dbusmenu.Menuitem.new()
        if label is None:
            item.property_set('type', 'separator')
        else:
            item.property_set('label', label)
            item.property_set_bool('enabled', callback is not None)
            if callback:
                item.connect('item-activated', lambda *_: callback())
        if index is None:
            self.root.child_append(item)
        else:
            self.root.child_add_position(item, index)
        return item

    def draw_badges(self, badges):
        # GNOME uses plain text for XAyatanaLabel. A wide icon keeps the four
        # colours independent of emoji fonts and of the system text colour.
        width = sum(83 if code in ('AC', 'AG') else 68 for code, _, _ in badges) - 4
        image = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, 20)
        view = Canvas(cairo.Context(image), width)
        x = 0
        for code, value, tint in badges:
            name = {'Cx': 'Codex', 'Cl': 'Claude'}.get(code, 'Antigravity')
            size = 79 if code in ('AC', 'AG') else 64
            color = TINT[tint]
            view.rect(x, 0, size, 20, 6, '#101722', .96)
            view.icon(name, x + 11, 10, 18)
            if code in ('AC', 'AG'):
                view.text(x + 23, 14, 'G' if code == 'AG' else 'C+', 11, '#e1e9fa', True)
            view.dot(x + size - 38, 10, 3, color)
            view.text(x + size - 4, 14, value, 13, color, True, 1, 29)
            x += size + 4
        path = self.directory / f'pace-{monotonic_ns()}.png'
        image.write_to_png(str(path))
        self.props['IconName'] = GLib.Variant('s', str(path))
        alt = '   '.join(f'{code} {value}' for code, value, _ in badges)
        self.props['IconAccessibleDesc'] = GLib.Variant('s', alt)
        self.bus.emit_signal(None, PATH, IFACE, 'NewIcon', None)
        for previous in sorted(self.directory.glob('pace-*.png'), key=lambda f: f.stat().st_mtime)[:-2]:
            previous.unlink()

    def sync(self, badges, descriptions, busy):
        while len(self.details) > len(descriptions):
            self.root.child_delete(self.details.pop())
        for i, text in enumerate(descriptions):
            if i >= len(self.details):
                self.details.append(self.entry(text, self.app.open_panel, 3 + i))
            elif self.details[i].property_get('label') != text:
                self.details[i].property_set('label', text)
        if self.badges != badges:
            self.draw_badges(badges)
            self.badges = badges
        self.refresh.property_set_bool('enabled', not busy)
