"""Pruebas con ventana real (necesitan una sesión X). Verifican el manejo de errores de conexión."""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

HAVE_X = bool(os.environ.get("DISPLAY"))
if HAVE_X:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk
    from clima_glass import weather
    from clima_glass.config import Config
    from clima_glass.widget import WeatherWindow
    from test_core import sample


def pump(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if cond():
            return True
        time.sleep(0.02)
    return False


@unittest.skipUnless(HAVE_X, "sin DISPLAY")
class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig_fetch, self.orig_cache = weather.fetch, weather.CACHE_PATH
        weather.CACHE_PATH = os.path.join(self.tmp.name, "w.json")
        self.cfg = Config(os.path.join(self.tmp.name, "c.json"))
        self.mode = "fail"
        self.calls = 0
        def fake_fetch(lat, lon):
            self.calls += 1
            if self.mode == "fail":
                raise weather.WeatherError("sin red")
            d = sample()
            d["lat"], d["lon"] = lat, lon
            return d
        weather.fetch = fake_fetch

    def tearDown(self):
        weather.fetch, weather.CACHE_PATH = self.orig_fetch, self.orig_cache
        self.tmp.cleanup()

    def test_offline_start_then_recovery_keeps_cache(self):
        old = sample()
        old["fetched_at"] -= 3 * 3600                       # datos guardados hace 3 horas
        weather.save_cache(old)
        win = WeatherWindow(None, self.cfg)
        self.assertIsNotNone(win.data)                       # arranca mostrando la caché
        self.assertTrue(pump(lambda: win.error is not None))  # el primer intento falla
        self.assertEqual(win.error, "sin red")
        self.assertIsNotNone(win.data)                       # y sigue mostrando los datos viejos
        self.assertEqual(win.fails, 1)
        self.assertLessEqual(win.next_try - time.time(), 31)  # reintento pronto (backoff 30 s)
        self.mode = "ok"
        win.next_try = 0
        win._tick()                                          # el reloj interno reintenta solo
        self.assertTrue(pump(lambda: win.error is None and win.fails == 0))
        self.assertGreater(win.data["fetched_at"], old["fetched_at"] + 3 * 3600 - 5)
        self.assertGreater(win.next_try, time.time() + self.cfg["refresh_min"] * 60 - 10)
        win.destroy()

    def test_backoff_grows_and_is_capped(self):
        win = WeatherWindow(None, self.cfg)
        pump(lambda: win.fails >= 1)
        for _ in range(8):
            win.next_try = 0
            before = win.fails
            win.refresh()
            pump(lambda: win.fails > before)
        self.assertLessEqual(win.next_try - time.time(), 601)
        self.assertIsNone(win.data)                           # sin caché ni red: pantalla "sin datos", sin excepciones
        win.destroy()

    def test_stale_response_after_city_change_is_dropped(self):
        self.mode = "ok"
        win = WeatherWindow(None, self.cfg)
        pump(lambda: win.data is not None)
        win.set_location("Madrid", "España", 40.4, -3.7)
        win._fetched(win._fetch_gen - 1, sample(), None)      # respuesta tardía de la ciudad anterior
        self.assertTrue(pump(lambda: win.data is not None and abs(win.data["lat"] - 40.4) < 0.01))
        win.destroy()


if __name__ == "__main__":
    unittest.main()
