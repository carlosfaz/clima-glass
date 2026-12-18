"""Aplicación: una sola instancia, menú contextual y ciclo de vida."""
import os
import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk

from . import APP_ID, __version__
from .config import Config
from .settings_ui import SettingsWindow
from .widget import WeatherWindow


class ClimaApp(Gtk.Application):
    def __init__(self, cfg=None, open_settings=False):
        super().__init__(application_id=os.environ.get("CLIMA_GLASS_APP_ID", APP_ID),   # solo para pruebas en paralelo
                          flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.cfg = cfg or Config()
        self.win = None
        self.settings = None
        self._open_settings = open_settings

    def do_activate(self):
        if self.win is None:
            self.win = WeatherWindow(self, self.cfg)
            self.add_window(self.win)
            self.win.show_all()
            if self._open_settings:
                self.show_settings()
        else:
            self.show_settings()             # lanzar el programa otra vez = abrir sus ajustes

    def show_settings(self):
        if self.settings is None:
            self.settings = SettingsWindow(self.win)
        self.settings.show_all()
        self.settings.results.hide()
        self.settings.present()

    def popup_menu(self, ev):
        m = Gtk.Menu()

        def item(label, cb):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda *_: cb())
            m.append(mi)
        item("Actualizar ahora", self.win.refresh_all)
        item("Cambiar a °F" if self.cfg["units"] == "c" else "Cambiar a °C", self._toggle_units)
        item("Ajustes…", self.show_settings)
        m.append(Gtk.SeparatorMenuItem())
        item("Salir", self.quit)
        m.show_all()
        m.popup_at_pointer(ev)
        self._menu = m

    def _toggle_units(self):
        self.cfg.update(units="f" if self.cfg["units"] == "c" else "c")
        self.cfg.save()
        self.win.queue_draw()


def run(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--version" in argv:
        print("clima-glass %s" % __version__)
        return 0
    if "--help" in argv or "-h" in argv:
        print("Uso: clima-glass [--settings] [--version]\n  --settings   abre también la ventana de ajustes")
        return 0
    GLib.set_prgname("clima-glass")          # WM_CLASS y nombre en el gestor de tareas
    app = ClimaApp(open_settings="--settings" in argv)
    return app.run([sys.argv[0]])
