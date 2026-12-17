#!/usr/bin/python3
"""JARVIS floating widget: a small glowing icon that opens a compact chat box.

Runs on the system python3 (GTK 3 + WebKit2 come from Ubuntu packages, not the .venv).
Click the icon to open the chat; drag it to move it; right-click for a menu.
Box buttons: _ back to the icon, fit to screen (toggle), x quit the widget (the JARVIS server keeps running).
"""
import math
import signal
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, GLib, Gtk, WebKit2  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import widget_logic as wl  # noqa: E402

URL = "http://localhost:8000"
POS_FILE = Path.home() / ".config" / "jarvis" / "widget.json"

CSS = b"""
window.jarvis { background: transparent; }
.box {
  background: #04101d;
  border: 1px solid #16324d;
  border-radius: 14px;
}
.bar { background: #0a1c2e; border-radius: 14px 14px 0 0; border-bottom: 1px solid #16324d; padding: 4px 6px 4px 14px; }
.bar label { color: #8fe3ff; font-weight: bold; letter-spacing: 2px; }
.bar button {
  background: transparent; border: none; box-shadow: none; color: #6d87a0;
  min-width: 30px; min-height: 26px; padding: 0; border-radius: 7px;
}
.bar button:hover { background: #16324d; color: #d3e2ef; }
.bar button.quit:hover { background: #8a2b2b; color: #ffffff; }
.web { border-radius: 0 0 14px 14px; }
"""

STARTING_HTML = """<html><body style="background:#04101d;color:#6d87a0;font:15px Ubuntu,sans-serif;
display:grid;place-items:center;height:90vh;margin:0">JARVIS is starting&hellip;</body></html>"""


class Widget(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="JARVIS")
        self.get_style_context().add_class("jarvis")
        self.set_decorated(False)
        self.set_keep_above(True)
        self.stick()  # on every workspace
        self.set_icon_name("utilities-terminal")
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.set_app_paintable(True)

        self.mode = "icon"
        self.maximized = False
        self.press = None          # (x_root, y_root, button, time) while the icon is held down
        self.save_id = 0
        self.retry_id = 0
        self.phase = 0.0

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.set_hhomogeneous(False)  # size to the visible child, so the icon can be 64 px
        self.stack.set_vhomogeneous(False)
        self.stack.add_named(self._build_icon(), "icon")
        self.stack.add_named(self._build_box(), "box")
        self.add(self.stack)

        self.connect("configure-event", self._on_configure)
        self.connect("window-state-event", self._on_state)
        self.connect("delete-event", lambda *a: (self.get_application().quit(), True)[1])

        self.show_all()
        self.show_icon()
        GLib.timeout_add(50, self._tick)

    # ---------- screen helpers ----------
    def _workarea(self):
        display = Gdk.Display.get_default()
        win = self.get_window()
        mon = display.get_monitor_at_window(win) if win else display.get_primary_monitor()
        mon = mon or display.get_monitor(0)
        return mon.get_workarea()  # excludes the top bar / dock

    def _icon_pos(self):
        wa = self._workarea()
        x, y = wl.load_pos(POS_FILE, wa.width, wa.height)
        return wa.x + x, wa.y + y

    # ---------- icon ----------
    def _build_icon(self):
        area = Gtk.DrawingArea()
        area.set_size_request(wl.ICON, wl.ICON)
        area.connect("draw", self._draw_icon)
        ev = Gtk.EventBox()
        ev.set_visible_window(False)
        ev.set_above_child(True)  # catch clicks before the drawing area's own window does
        ev.add(area)
        ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                      | Gdk.EventMask.POINTER_MOTION_MASK)
        ev.connect("button-press-event", self._icon_press)
        ev.connect("motion-notify-event", self._icon_motion)
        ev.connect("button-release-event", self._icon_release)
        ev.set_tooltip_text("JARVIS: click to chat, drag to move, right-click for menu")
        self.icon_area = area
        return ev

    def _draw_icon(self, area, cr):
        s = wl.ICON
        c = s / 2
        glow = 0.75 + 0.25 * math.sin(self.phase)   # gentle breathing
        cr.set_operator(0)  # CLEAR
        cr.paint()
        cr.set_operator(2)  # OVER
        # soft halo
        for i in range(6, 0, -1):
            cr.set_source_rgba(0.17, 0.71, 1.0, 0.035 * glow * i)
            cr.arc(c, c, s * 0.30 + i * 1.6, 0, 2 * math.pi)
            cr.fill()
        # dark disc
        cr.set_source_rgba(0.02, 0.06, 0.11, 0.95)
        cr.arc(c, c, s * 0.34, 0, 2 * math.pi)
        cr.fill()
        # main ring
        cr.set_line_width(3)
        cr.set_source_rgba(0.56, 0.89, 1.0, 0.65 + 0.35 * glow)
        cr.arc(c, c, s * 0.30, 0, 2 * math.pi)
        cr.stroke()
        # rotating arcs
        cr.set_line_width(2)
        cr.set_source_rgba(0.17, 0.71, 1.0, 0.9)
        for k in range(3):
            a = self.phase * 0.6 + k * 2 * math.pi / 3
            cr.arc(c, c, s * 0.21, a, a + 0.9)
            cr.stroke()
        # core
        cr.set_source_rgba(0.56, 0.89, 1.0, 0.55 * glow)
        cr.arc(c, c, s * 0.08, 0, 2 * math.pi)
        cr.fill()
        return False

    def _tick(self):
        if self.mode == "icon" and self.get_visible():
            self.phase += 0.12
            self.icon_area.queue_draw()
        return True

    def _icon_press(self, w, ev):
        if ev.button == 3:
            self._menu(ev)
            return True
        if ev.button == 1 and ev.type == Gdk.EventType.BUTTON_PRESS:
            self.press = (ev.x_root, ev.y_root, ev.button, ev.time)
        return True

    def _icon_motion(self, w, ev):
        if self.press and wl.is_drag(ev.x_root - self.press[0], ev.y_root - self.press[1]):
            x, y, button, t = self.press
            self.press = None
            self.begin_move_drag(button, int(x), int(y), t)  # window manager moves it; configure-event saves it
        return True

    def _icon_release(self, w, ev):
        if self.press and ev.button == 1:
            self.press = None
            self.show_box()
        return True

    def _menu(self, ev):
        menu = Gtk.Menu()
        for label, fn in (("Open JARVIS", self.show_box), ("Open in browser", self._open_browser),
                          ("Quit widget", self.get_application().quit)):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda _i, f=fn: f())
            menu.append(item)
        menu.show_all()
        menu.attach_to_widget(self, None)
        menu.popup_at_pointer(ev)

    def _open_browser(self):
        Gtk.show_uri_on_window(self, URL, Gdk.CURRENT_TIME)

    # ---------- chat box ----------
    def _build_box(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.get_style_context().add_class("box")

        bar = Gtk.Box(spacing=2)
        bar.get_style_context().add_class("bar")
        title = Gtk.Label(label="JARVIS", xalign=0)
        bar.pack_start(title, True, True, 0)
        for icon, tip, fn, cls in (("window-minimize-symbolic", "Minimize to icon", self.show_icon, None),
                                   ("view-fullscreen-symbolic", "Fit to screen", self.toggle_fit, None),
                                   ("window-close-symbolic", "Quit widget", self.get_application().quit, "quit")):
            b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.MENU)
            b.set_tooltip_text(tip)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.connect("clicked", lambda _b, f=fn: f())
            if cls:
                b.get_style_context().add_class(cls)
            if fn == self.toggle_fit:
                self.fit_btn = b
            bar.pack_start(b, False, False, 0)
        drag = Gtk.EventBox()
        drag.add(bar)
        drag.connect("button-press-event", self._bar_press)

        self.web = WebKit2.WebView()
        self.web.get_style_context().add_class("web")
        settings = self.web.get_settings()
        settings.set_javascript_can_access_clipboard(True)  # Copy buttons on code blocks
        self.web.connect("load-failed", self._load_failed)
        self.web.load_uri(URL)

        box.pack_start(drag, False, False, 0)
        box.pack_start(self.web, True, True, 0)
        return box

    def _bar_press(self, w, ev):
        if ev.button == 1 and ev.type == Gdk.EventType._2BUTTON_PRESS:
            self.toggle_fit()
        elif ev.button == 1 and not self.maximized:
            self.begin_move_drag(ev.button, int(ev.x_root), int(ev.y_root), ev.time)
        return True

    def _load_failed(self, web, event, uri, error):
        if error.matches(WebKit2.NetworkError.quark(), WebKit2.NetworkError.CANCELLED):
            return False
        web.load_alternate_html(STARTING_HTML, uri, None)  # server not up yet: show a note and retry
        if not self.retry_id:
            self.retry_id = GLib.timeout_add_seconds(2, self._retry)
        return True

    def _retry(self):
        self.retry_id = 0
        self.web.load_uri(URL)
        return False

    # ---------- modes ----------
    def show_icon(self):
        if self.maximized:
            self.unmaximize()
        self.mode = "icon"
        self.stack.set_visible_child_name("icon")
        self.set_skip_taskbar_hint(True)
        self.resize(wl.ICON, wl.ICON)
        self.move(*self._icon_pos())

    def show_box(self):
        ix, iy = self._icon_pos()
        wa = self._workarea()
        x, y = wl.box_pos(ix - wa.x, iy - wa.y, wa.width, wa.height)
        self.mode = "box"
        self.stack.set_visible_child_name("box")
        self.set_skip_taskbar_hint(False)
        self.resize(wl.BOX_W, wl.BOX_H)
        self.move(wa.x + x, wa.y + y)
        self.present()
        self.web.grab_focus()

    def toggle_fit(self):
        if self.maximized:
            self.unmaximize()
        else:
            self.maximize()

    def _on_state(self, w, ev):
        self.maximized = bool(ev.new_window_state & Gdk.WindowState.MAXIMIZED)
        self.fit_btn.set_image(Gtk.Image.new_from_icon_name(
            "view-restore-symbolic" if self.maximized else "view-fullscreen-symbolic", Gtk.IconSize.MENU))
        self.fit_btn.set_tooltip_text("Back to small box" if self.maximized else "Fit to screen")
        return False

    def _on_configure(self, w, ev):
        if self.mode == "icon":  # remember where the icon was dragged to (debounced)
            if self.save_id:
                GLib.source_remove(self.save_id)
            self.save_id = GLib.timeout_add(400, self._save_icon_pos)
        return False

    def _save_icon_pos(self):
        self.save_id = 0
        if self.mode == "icon":
            x, y = self.get_position()
            wa = self._workarea()
            wl.save_pos(POS_FILE, x - wa.x, y - wa.y)
        return False


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="local.jarvis.widget")
        self.win = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        if self.win:            # launched again (app menu): just bring it forward
            self.win.present()
            return
        self.win = Widget(self)


def main():
    app = App()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
