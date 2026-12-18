"""Ventana de ajustes. Los cambios se aplican en vivo y se guardan al instante."""
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from . import autostart, weather
from .config import REFRESH_CHOICES

THEME_LABELS = (("auto", "Automático (según el fondo)"), ("dark", "Oscuro"), ("light", "Claro"))


class SettingsWindow(Gtk.Window):
    def __init__(self, widget):
        super().__init__(title="Ajustes de Clima Glass")
        self.w, self.cfg = widget, widget.cfg
        self.set_default_size(440, -1)
        self.set_border_width(16)
        self.set_resizable(False)
        self.connect("delete-event", lambda *a: (self.hide(), True)[1])
        self._results = []
        self._searching = 0

        grid = Gtk.Grid(column_spacing=12, row_spacing=10)
        self.add(grid)
        r = 0

        def label(text, row, bold=False):
            l = Gtk.Label(label=text, xalign=0)
            if bold:
                l.set_markup("<b>%s</b>" % text)
            grid.attach(l, 0, row, 1, 1)
            return l

        # --- ubicación
        label("Ubicación", r, True); r += 1
        label("Ciudad", r)
        self.entry = Gtk.SearchEntry(hexpand=True, placeholder_text="Escribe una ciudad y pulsa Enter")
        self.entry.connect("activate", lambda e: self._search())
        grid.attach(self.entry, 1, r, 1, 1); r += 1
        self.results = Gtk.ComboBoxText()
        self.results.set_no_show_all(True)
        self.results.connect("changed", self._picked)
        grid.attach(self.results, 1, r, 1, 1); r += 1
        self.status = Gtk.Label(xalign=0)
        self.status.get_style_context().add_class("dim-label")
        grid.attach(self.status, 1, r, 1, 1); r += 1
        label("Coordenadas", r)
        box = Gtk.Box(spacing=6)
        self.lat = Gtk.SpinButton.new_with_range(-90, 90, 0.0001); self.lat.set_digits(4)
        self.lon = Gtk.SpinButton.new_with_range(-180, 180, 0.0001); self.lon.set_digits(4)
        self.lat.set_value(self.cfg["lat"]); self.lon.set_value(self.cfg["lon"])
        use = Gtk.Button(label="Usar")
        use.connect("clicked", self._manual_coords)
        for x in (Gtk.Label(label="Lat"), self.lat, Gtk.Label(label="Lon"), self.lon, use):
            box.pack_start(x, False, False, 0)
        grid.attach(box, 1, r, 1, 1); r += 1

        label("Ubicación automática", r)
        self.auto = Gtk.Switch(halign=Gtk.Align.START); self.auto.set_active(self.cfg["auto_location"])
        self.auto.connect("notify::active", lambda s_, p: self._auto_toggled(s_.get_active()))
        ab = Gtk.Box(spacing=8)
        ab.pack_start(self.auto, False, False, 0)
        hint = Gtk.Label(label="Según tu IP, cada vez que te conectas (con el dispatcher instalado)", xalign=0)
        hint.get_style_context().add_class("dim-label")
        ab.pack_start(hint, False, False, 0)
        grid.attach(ab, 1, r, 1, 1); r += 1

        # --- datos
        grid.attach(Gtk.Separator(), 0, r, 2, 1); r += 1
        label("Datos", r, True); r += 1
        label("Unidades", r)
        ub = Gtk.Box(spacing=6)
        c = Gtk.RadioButton.new_with_label(None, "°C  (km/h)")
        f = Gtk.RadioButton.new_with_label_from_widget(c, "°F  (mph)")
        (f if self.cfg["units"] == "f" else c).set_active(True)
        f.connect("toggled", lambda b: self._set(units="f" if b.get_active() else "c", redraw=True))
        ub.pack_start(c, False, False, 0); ub.pack_start(f, False, False, 0)
        grid.attach(ub, 1, r, 1, 1); r += 1
        label("Actualizar cada", r)
        self.refresh = Gtk.ComboBoxText()
        choices = sorted(set(REFRESH_CHOICES) | {self.cfg["refresh_min"]})
        for m in choices:
            self.refresh.append(str(m), ("%d min" % m) if m < 60 else ("%d h" % (m // 60) if m % 60 == 0 else "%d min" % m))
        self.refresh.set_active_id(str(self.cfg["refresh_min"]))
        self.refresh.connect("changed", lambda b: self._set(refresh_min=int(b.get_active_id())))
        grid.attach(self.refresh, 1, r, 1, 1); r += 1

        # --- aspecto
        grid.attach(Gtk.Separator(), 0, r, 2, 1); r += 1
        label("Aspecto", r, True); r += 1
        label("Modo", r)
        self.theme = Gtk.ComboBoxText()
        for k, t in THEME_LABELS:
            self.theme.append(k, t)
        self.theme.set_active_id(self.cfg["theme"])
        self.theme.connect("changed", lambda b: self._set(theme=b.get_active_id(), look=True))
        grid.attach(self.theme, 1, r, 1, 1); r += 1
        for key, name, lo, hi, step in (("opacity", "Opacidad del cristal", 0, 100, 5),
                                         ("blur", "Desenfoque", 0, 100, 5),
                                         ("scale", "Tamaño del widget (%)", 60, 160, 5)):
            label(name, r)
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
            sc.set_value(self.cfg[key]); sc.set_hexpand(True); sc.set_value_pos(Gtk.PositionType.RIGHT)
            sc.connect("value-changed", lambda s, k=key: self._slider(k, s))
            grid.attach(sc, 1, r, 1, 1); r += 1
        label("Tinte según el clima", r)
        sw = Gtk.Switch(halign=Gtk.Align.START); sw.set_active(self.cfg["sky_tint"])
        sw.connect("notify::active", lambda s, p: self._set(sky_tint=s.get_active(), redraw=True))
        grid.attach(sw, 1, r, 1, 1); r += 1

        # --- sistema
        grid.attach(Gtk.Separator(), 0, r, 2, 1); r += 1
        label("Sistema", r, True); r += 1
        label("Iniciar con la sesión", r)
        sa = Gtk.Switch(halign=Gtk.Align.START); sa.set_active(autostart.enabled())
        sa.connect("notify::active", lambda s, p: autostart.set_enabled(s.get_active()))
        grid.attach(sa, 1, r, 1, 1); r += 1
        self.show_all()
        self.results.hide()

    # ------------------------------------------------------------------ cambios
    def _set(self, look=False, redraw=False, **kw):
        self.cfg.update(**kw)
        self.cfg.save()
        if look:
            self.w.refresh_look()
        elif redraw:
            self.w.queue_draw()

    def _auto_toggled(self, on):
        self._set(auto_location=on)
        if on:
            self.w._locate_now()            # al activarlo, comprobar dónde estás ahora mismo

    def _slider(self, key, scale):
        self._set(**{key: int(scale.get_value())}, look=key in ("blur", "scale", "opacity"))

    # ------------------------------------------------------------------ búsqueda de ciudad
    def _search(self):
        q = self.entry.get_text()
        if len(q.strip()) < 2:
            return
        self._searching += 1
        gen = self._searching
        self.status.set_text("Buscando…")

        def work():
            try:
                res, err = weather.search_cities(q), None
            except weather.WeatherError as e:
                res, err = [], str(e)
            GLib.idle_add(self._show_results, gen, res, err)
        threading.Thread(target=work, daemon=True).start()

    def _show_results(self, gen, res, err):
        if gen != self._searching:
            return False
        self._results = res
        self.results.handler_block_by_func(self._picked)
        self.results.remove_all()
        for i, r in enumerate(res):
            self.results.append(str(i), "%s — %s" % (r["name"], r["region"]) if r["region"] else r["name"])
        self.results.handler_unblock_by_func(self._picked)
        if err:
            self.status.set_text("No se pudo buscar: %s" % err)
        elif not res:
            self.status.set_text("Sin resultados.")
        else:
            self.status.set_text("Elige una de las %d coincidencias:" % len(res))
            self.results.show()
            self.results.popup()
        return False

    def _picked(self, combo):
        i = combo.get_active_id()
        if i is None:
            return
        r = self._results[int(i)]
        self.lat.set_value(r["lat"]); self.lon.set_value(r["lon"])
        self.auto.set_active(False)              # elegir a mano desactiva la ubicación automática
        self.w.set_location(r["name"], r["region"], r["lat"], r["lon"])
        self.status.set_text("Ciudad cambiada a %s." % r["name"])

    def _manual_coords(self, _b):
        lat, lon = self.lat.get_value(), self.lon.get_value()
        self.auto.set_active(False)
        self.w.set_location("%.2f, %.2f" % (lat, lon), "Coordenadas", lat, lon)
        self.status.set_text("Usando coordenadas manuales.")
