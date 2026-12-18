"""La ventana del widget: transparente, sin bordes, pegada al escritorio, arrastrable."""
import os
import threading
import time

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from . import backdrop, locate, render, weather

BACKDROP_POLL_S = 5         # cada cuánto se mira si el fondo de pantalla cambió
FADE_S = 0.45               # duración del fundido cuando el fondo cambia
DRAG_RECAPTURE_S = 0.12     # mientras se arrastra, el fondo se recaptura como máximo así de seguido
TICK_S = 60                 # reloj interno: "hace x min" y decidir cuándo refrescar


class WeatherWindow(Gtk.Window):
    def __init__(self, app, cfg):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.app, self.cfg = app, cfg
        self.data = weather.load_cache(cfg["lat"], cfg["lon"])
        self.error = None
        self.loading = False
        self.fails = 0
        self.next_try = 0.0
        self._fetch_gen = 0                 # descarta respuestas de una ciudad que ya no es la actual
        self.backdrop = self.old_backdrop = None
        self.theme = "dark"
        self.fade = 1.0
        self._fade_start = None
        self._drag = None
        self._last_cap = 0.0
        self._cap_key = None
        self._text_stamp = None

        screen = self.get_screen()
        vis = screen.get_rgba_visual()
        if vis is not None:
            self.set_visual(vis)
        self.composited = vis is not None and screen.is_composited()
        self.set_app_paintable(True)
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_type_hint(Gdk.WindowTypeHint.NORMAL)     # ventana normal: sale en la lista de ventanas y se puede mover de escritorio
        self.set_keep_below(True)           # encima del fondo, debajo de las demás ventanas
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.set_title("Clima Glass")
        self.set_role("clima-glass")
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK)
        self.connect("draw", self._on_draw)
        self.connect("button-press-event", self._on_press)
        self.connect("button-release-event", self._on_release)
        self.connect("motion-notify-event", self._on_motion)
        self.connect("delete-event", lambda *a: True)
        self.connect("map-event", self._on_map)
        self.apply_size()
        self._place_initial()

        self._watch_config()
        if cfg["auto_location"]:
            GLib.timeout_add_seconds(20, self._locate_at_start)
        GLib.timeout_add_seconds(TICK_S, self._tick)
        GLib.timeout_add_seconds(BACKDROP_POLL_S, self._poll_backdrop)
        GLib.idle_add(self._first_refresh)

    # ------------------------------------------------------------------ geometría
    def apply_size(self):
        w, h = render.window_size(self.cfg["scale"])
        self.set_size_request(w, h)
        self.resize(w, h)
        self.queue_draw()

    def _panel_offset(self):
        return int(render.SHADOW * self.cfg["scale"] / 100.0)

    def _place_initial(self):
        off = self._panel_offset()
        x, y = self.cfg["x"], self.cfg["y"]
        w, h = render.window_size(self.cfg["scale"])
        disp = Gdk.Display.get_default()
        mon = disp.get_primary_monitor() or disp.get_monitor(0)
        wa = mon.get_workarea()
        if x is None or y is None:
            x, y = wa.x + wa.width - (w - 2 * off) - 40, wa.y + 30
        # que no quede fuera de la pantalla (cambio de resolución / monitor desconectado)
        full = Gdk.Rectangle()
        full.x, full.y, full.width, full.height = 0, 0, disp.get_default_screen().get_width(), disp.get_default_screen().get_height()
        x = max(-off + 10, min(x, full.width - w + off - 10))
        y = max(-off + 10, min(y, full.height - h + off - 10))
        self.move(x - off, y - off)

    def panel_pos(self):
        x, y = self.get_position()
        off = self._panel_offset()
        return x + off, y + off

    def save_position(self):
        x, y = self.panel_pos()
        self.cfg.update(x=x, y=y)
        self.cfg.save()

    # ------------------------------------------------------------------ dibujo
    def _on_draw(self, _w, cr):
        pos = self.get_position()
        st = render.State(self.cfg, self.data, self.backdrop, self.theme, self.error, self.loading,
                          win_pos=pos, fade=self.fade, old_backdrop=self.old_backdrop if self.fade < 1 else None)
        render.draw(cr, st)
        return True

    def _on_map(self, *a):
        GLib.idle_add(self._capture, True)

    # ------------------------------------------------------------------ fondo desenfocado
    def _capture(self, force=False):
        """Lee el fondo bajo el widget. Si cambió, lo desenfoca y arranca un fundido de 450 ms."""
        if not self.get_mapped():
            return False
        pos = self.get_position()
        w, h = render.window_size(self.cfg["scale"])
        b = backdrop.capture(pos[0], pos[1], w, h, self.cfg["blur"], None if force else self._cap_key)
        self._last_cap = time.monotonic()
        if b is None:
            return False
        self._cap_key = b.key
        # el color de texto se decide con lo claro que sea el fondo; durante un fundido se anima
        new_theme = render.resolve_theme(self.cfg["theme"], b.luminance, self.theme)
        if self._drag or self.backdrop is None:
            self.old_backdrop, self.fade = None, 1.0            # arrastrando o primera vez: sin fundido
        else:
            self.old_backdrop, self.fade, self._fade_start = self.backdrop, 0.0, time.monotonic()
            self.add_tick_callback(self._fade_tick)
        self.backdrop = b
        self.theme = new_theme
        self.queue_draw()
        return False

    def _fade_tick(self, widget, clock):
        if self._fade_start is None:
            return False
        k = (time.monotonic() - self._fade_start) / FADE_S
        if k >= 1:
            self.fade, self.old_backdrop, self._fade_start = 1.0, None, None
            self.queue_draw()
            return False
        self.fade = 1 - (1 - k) ** 4            # sale rápido y frena, igual que las transiciones del escritorio
        self.queue_draw()
        return True

    def _poll_backdrop(self):
        self._capture()
        return True

    def refresh_look(self):
        """Tras cambiar ajustes visuales (tamaño, desenfoque, tema, opacidad)."""
        self.apply_size()
        self._cap_key = None
        self.theme = render.resolve_theme(self.cfg["theme"], self.backdrop.luminance if self.backdrop else None, self.theme)
        GLib.idle_add(self._capture, True)
        self.queue_draw()

    # ------------------------------------------------------------------ ubicación automática
    def _watch_config(self):
        """`clima-glass --locate` (lo lanza NetworkManager) edita config.json: aquí nos enteramos al instante."""
        d = Gio.File.new_for_path(os.path.dirname(self.cfg.path))
        try:
            self._mon = d.monitor_directory(Gio.FileMonitorFlags.NONE, None)
            self._mon.connect("changed", self._config_changed)
        except GLib.Error:
            self._mon = None

    def _config_changed(self, mon, f, other, event):
        if f.get_basename() != os.path.basename(self.cfg.path) or event not in (
                Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.RENAMED, Gio.FileMonitorEvent.CREATED):
            return
        old = (self.cfg["lat"], self.cfg["lon"])
        self.cfg.load()
        if (self.cfg["lat"], self.cfg["lon"]) != old:
            self._location_changed()
        self.queue_draw()

    def _location_changed(self):
        self.data = weather.load_cache(self.cfg["lat"], self.cfg["lon"])
        self.error, self.fails, self.loading = None, 0, False
        self.refresh()

    def refresh_all(self):
        """Actualizar a mano: con ubicación automática, primero revisa dónde estás."""
        if self.cfg["auto_location"]:
            self._locate_now()
        self.refresh()

    def _locate_at_start(self):
        self._locate_now()
        return False

    def _locate_now(self):
        def work():
            try:
                found = locate.locate()
            except RuntimeError:
                return
            GLib.idle_add(self._located, found)
        threading.Thread(target=work, daemon=True).start()

    def _located(self, found):
        if self.cfg["auto_location"] and locate.apply(self.cfg, found):
            self._location_changed()
        return False

    # ------------------------------------------------------------------ datos
    def _first_refresh(self):
        self.refresh()
        return False

    def refresh(self, force=True):
        """Pide datos nuevos en un hilo; la interfaz nunca se bloquea por la red."""
        if self.loading:
            return
        self.loading = True
        self._fetch_gen += 1
        gen, lat, lon = self._fetch_gen, self.cfg["lat"], self.cfg["lon"]
        self.queue_draw()

        def work():
            try:
                res, err = weather.fetch(lat, lon), None
            except weather.WeatherError as e:
                res, err = None, str(e)
            GLib.idle_add(self._fetched, gen, res, err)
        threading.Thread(target=work, daemon=True).start()

    def _fetched(self, gen, res, err):
        if gen != self._fetch_gen:              # ya cambiaron de ciudad: esta respuesta es vieja
            return False
        self.loading = False
        if res is not None:
            self.data, self.error, self.fails = res, None, 0
            weather.save_cache(res)
            self.next_try = time.time() + self.cfg["refresh_min"] * 60
        else:
            self.error = err or "error"
            self.fails += 1
            self.next_try = time.time() + min(30 * 2 ** (self.fails - 1), 600)     # 30 s, 1 min, 2 min... máx. 10 min
        self.queue_draw()
        return False

    def set_location(self, city, region, lat, lon):
        self.cfg.update(city=city, region=region, lat=lat, lon=lon)
        self.cfg.save()
        self.data = weather.load_cache(lat, lon)
        self.error, self.fails, self.loading = None, 0, False
        self.refresh()
        self.queue_draw()

    def _tick(self):
        now = time.time()
        if not self.loading and now >= self.next_try and (self.data is None or now - self.data["fetched_at"] >= self.cfg["refresh_min"] * 60 - 5 or self.error):
            self.refresh()
        # el texto "hace x min" solo cambia de vez en cuando: no se redibuja si no hace falta
        stamp = (weather.age_text(self.data["fetched_at"], now) if self.data else None, self.error, self.loading)
        if stamp != self._text_stamp:
            self._text_stamp = stamp
            self.queue_draw()
        return True

    # ------------------------------------------------------------------ ratón
    def _on_press(self, w, ev):
        if ev.button == 1:
            if ev.type == Gdk.EventType._2BUTTON_PRESS:
                self.refresh_all()
                return True
            self._drag = (ev.x_root, ev.y_root, *self.get_position())
        elif ev.button == 3:
            self.app.popup_menu(ev)
        return True

    def _on_motion(self, w, ev):
        if self._drag:
            x0, y0, wx, wy = self._drag
            self.move(int(wx + ev.x_root - x0), int(wy + ev.y_root - y0))
            if time.monotonic() - self._last_cap > DRAG_RECAPTURE_S:
                self._capture()
            self.queue_draw()
        return True

    def _on_release(self, w, ev):
        if self._drag and ev.button == 1:
            moved = self._drag[2:] != tuple(self.get_position())
            self._drag = None
            if moved:
                self.save_position()
                GLib.idle_add(self._capture, True)
        return True
