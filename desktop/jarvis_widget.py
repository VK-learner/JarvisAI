#!/usr/bin/python3
"""JARVIS floating widget: a small glowing icon that opens a compact chat box.

Runs on the system python3 (GTK 3 + WebKit2 come from Ubuntu packages, not the .venv).
Two windows: the floating icon and the chat box (shown one at a time; the box is only hidden,
so the chat is kept). Click the icon to open the chat; drag it to move it; right-click the icon
or the box's title bar for a menu.
Box buttons: Minimize (back to the icon), Full screen / Small box (toggle), Quit (the server keeps running).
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
.bar .title { color: #8fe3ff; font-weight: bold; letter-spacing: 2px; }
.bar button {
  background: transparent; border: 1px solid #16324d; box-shadow: none; color: #b8cfe2;
  min-height: 24px; padding: 0 8px; border-radius: 7px; font-size: 12px;
}
.bar button:hover { background: #16324d; color: #d3e2ef; }
.bar button.quit:hover { background: #8a2b2b; color: #ffffff; }
.web { border-radius: 0 0 14px 14px; }
"""

STARTING_HTML = """<html><body style="background:#04101d;color:#6d87a0;font:15px Ubuntu,sans-serif;
display:grid;place-items:center;height:90vh;margin:0">JARVIS is starting&hellip;</body></html>"""


def _floating_window(app: Gtk.Application) -> Gtk.ApplicationWindow:
    win = Gtk.ApplicationWindow(application=app, title="JARVIS")
    win.get_style_context().add_class("jarvis")
    win.set_decorated(False)
    win.set_keep_above(True)
    win.stick()  # on every workspace
    win.set_icon_name("utilities-terminal")
    visual = win.get_screen().get_rgba_visual()
    if visual:
        win.set_visual(visual)
    win.set_app_paintable(True)
    win.connect("delete-event", lambda *a: (app.quit(), True)[1])
    return win


class Widget:
    def __init__(self, app: Gtk.Application):
        self.app = app
        self.maximized = False
        self.press = None          # (x_root, y_root, button, time) while the icon is held down
        self.save_id = 0
        self.retry_id = 0
        self.phase = 0.0
        self.ignore_moves_until = 0

        self.icon_win = _floating_window(app)
        self.icon_win.set_skip_taskbar_hint(True)
        self.icon_win.set_resizable(False)
        self.icon_win.add(self._build_icon())
        self.icon_win.connect("configure-event", self._on_icon_moved)

        self.box_win = _floating_window(app)
        self.box_win.set_default_size(wl.BOX_W, wl.BOX_H)
        self.box_win.add(self._build_box())
        self.box_win.connect("window-state-event", self._on_state)

        self.show_icon()
        GLib.timeout_add(50, self._tick)

    def present(self):
        """Launched again (app menu): bring JARVIS forward."""
        (self.box_win if self.box_win.get_visible() else self.icon_win).present()

    # ---------- screen helpers ----------
    def _workarea(self):
        display = Gdk.Display.get_default()
        win = self.icon_win.get_window()
        mon = display.get_monitor_at_window(win) if win else display.get_primary_monitor()
        mon = mon or (display.get_monitor(0) if display.get_n_monitors() else None)
        if mon:
            return mon.get_workarea()  # excludes the top bar / dock
        # No monitor yet: a remote desktop (RDP) login starts JARVIS before its screen exists.
        # Use the screen size (or a common default) instead of crashing with no icon.
        wa = Gdk.Rectangle()
        screen = Gdk.Screen.get_default()
        wa.x, wa.y = 0, 0
        wa.width = (screen.get_width() if screen else 0) or 1920
        wa.height = (screen.get_height() if screen else 0) or 1080
        return wa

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
        ev.set_tooltip_text("JARVIS: click to chat, drag to move, right-click for options")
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
        if self.icon_win.get_visible():
            self.phase += 0.12
            self.icon_area.queue_draw()
        return True

    def _icon_press(self, w, ev):
        if ev.button == 3:
            self._menu(ev, self.icon_win)
            return True
        if ev.button == 1 and ev.type == Gdk.EventType.BUTTON_PRESS:
            self.press = (ev.x_root, ev.y_root, ev.button, ev.time)
        return True

    def _icon_motion(self, w, ev):
        if self.press and wl.is_drag(ev.x_root - self.press[0], ev.y_root - self.press[1]):
            x, y, button, t = self.press
            self.press = None
            self.icon_win.begin_move_drag(button, int(x), int(y), t)  # window manager moves it; configure saves it
        return True

    def _icon_release(self, w, ev):
        if self.press and ev.button == 1:
            self.press = None
            self.show_small()
        return True

    def _on_icon_moved(self, w, ev):
        if GLib.get_monotonic_time() < self.ignore_moves_until:
            return False
        if self.save_id:  # remember where the icon was dragged to (debounced)
            GLib.source_remove(self.save_id)
        self.save_id = GLib.timeout_add(400, self._save_icon_pos)
        return False

    def _save_icon_pos(self):
        self.save_id = 0
        if self.icon_win.get_visible():
            x, y = self.icon_win.get_position()
            wa = self._workarea()
            wl.save_pos(POS_FILE, x - wa.x, y - wa.y)
        return False

    # ---------- menu ----------
    def _menu(self, ev, parent):
        """Right-click menu (icon or title bar): every window option in one place."""
        menu = Gtk.Menu()
        items = [("Open small chat box", self.show_small),
                 ("Full screen", self.show_full),
                 ("Minimize to icon", self.show_icon),
                 None,
                 ("Open in browser", self._open_browser),
                 None,
                 ("Quit JARVIS", self.app.quit)]
        for entry in items:
            if entry is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            label, fn = entry
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda _i, f=fn: f())
            menu.append(item)
        menu.show_all()
        menu.attach_to_widget(parent, None)
        menu.popup_at_pointer(ev)

    def _open_browser(self):
        Gtk.show_uri_on_window(None, URL, Gdk.CURRENT_TIME)

    # ---------- chat box ----------
    def _build_box(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.get_style_context().add_class("box")

        bar = Gtk.Box(spacing=4)
        bar.get_style_context().add_class("bar")
        title = Gtk.Label(label="JARVIS", xalign=0)
        title.get_style_context().add_class("title")
        bar.pack_start(title, True, True, 0)
        for text, tip, fn, cls in (("\u2013  Minimize", "Shrink to the floating icon (chat is kept)", self.show_icon, None),
                                   ("\u26f6  Full screen", "Fit to screen", self.toggle_fit, "fit"),
                                   ("\u2715  Quit", "Close JARVIS (reopen from the app menu)", self.app.quit, "quit")):
            b = Gtk.Button(label=text)
            b.set_tooltip_text(tip)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.connect("clicked", lambda _b, f=fn: f())
            if cls:
                b.get_style_context().add_class(cls)
            if cls == "fit":
                self.fit_btn = b
            bar.pack_start(b, False, False, 0)
        drag = Gtk.EventBox()
        drag.add(bar)
        drag.connect("button-press-event", self._bar_press)

        self.web = WebKit2.WebView()
        self.web.get_style_context().add_class("web")
        settings = self.web.get_settings()
        settings.set_javascript_can_access_clipboard(True)       # Copy buttons on code blocks
        settings.set_enable_media_stream(True)                   # mic for the talk button
        settings.set_media_playback_requires_user_gesture(False) # spoken replies
        self.web.connect("permission-request", self._permission)
        self.web.connect("load-failed", self._load_failed)
        self.web.load_uri(URL)

        box.pack_start(drag, False, False, 0)
        box.pack_start(self.web, True, True, 0)
        box.show_all()
        return box

    def _bar_press(self, w, ev):
        if ev.button == 3:
            self._menu(ev, self.box_win)
        elif ev.button == 1 and ev.type == Gdk.EventType._2BUTTON_PRESS:
            self.toggle_fit()
        elif ev.button == 1 and not self.maximized:
            self.box_win.begin_move_drag(ev.button, int(ev.x_root), int(ev.y_root), ev.time)
        return True

    def _permission(self, web, request):
        """Allow the microphone for JARVIS's own page only; refuse everything else."""
        uri = web.get_uri() or ""
        own_page = uri.startswith(URL + "/") or uri == URL
        if isinstance(request, WebKit2.UserMediaPermissionRequest) and own_page \
                and request.props.is_for_audio_device and not request.props.is_for_video_device:
            request.allow()
        else:
            request.deny()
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
            self.box_win.unmaximize()   # so it reopens as the small box
        self.box_win.hide()
        pos = self._icon_pos()
        self.ignore_moves_until = GLib.get_monotonic_time() + 1_000_000  # don't save where Ubuntu first places it
        self.icon_win.move(*pos)
        self.icon_win.show_all()
        self.icon_win.move(*pos)  # again after mapping: the window manager may have placed it elsewhere

    def show_small(self):
        if self.box_win.get_visible() and self.maximized:
            self.box_win.unmaximize()
            return
        ix, iy = self._icon_pos()
        wa = self._workarea()
        x, y = wl.box_pos(ix - wa.x, iy - wa.y, wa.width, wa.height)
        self.icon_win.hide()
        self.box_win.resize(wl.BOX_W, wl.BOX_H)
        self.box_win.move(wa.x + x, wa.y + y)
        self.box_win.present()
        self.web.grab_focus()

    def show_full(self):
        if not self.box_win.get_visible():
            self.show_small()
        self.box_win.maximize()

    def toggle_fit(self):
        if self.maximized:
            self.box_win.unmaximize()
        else:
            self.box_win.maximize()

    def _on_state(self, w, ev):
        self.maximized = bool(ev.new_window_state & Gdk.WindowState.MAXIMIZED)
        self.fit_btn.set_label("\u2750  Small box" if self.maximized else "\u26f6  Full screen")
        self.fit_btn.set_tooltip_text("Back to the small chat box" if self.maximized else "Fit to screen")
        return False


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="local.jarvis.widget")
        self.widget = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        if self.widget:            # launched again (app menu): just bring it forward
            self.widget.present()
            return
        self.widget = Widget(self)


def main():
    app = App()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
