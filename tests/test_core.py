import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import cairo

from clima_glass import backdrop, render, weather
from clima_glass.config import Config, DEFAULTS

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "forecast.json")


def sample():
    with open(FIX) as f:
        return weather.parse_forecast(json.load(f), 19.4326, -99.1332)


class WeatherTests(unittest.TestCase):
    def test_parse_and_views(self):
        d = sample()
        self.assertEqual(len(next_h := weather.next_hours(d, 6)), 6)
        self.assertEqual(next_h[0]["time"][:13], d["current"]["time"][:13])      # la primera es la hora actual
        days = weather.next_days(d, 5)
        self.assertEqual(len(days), 5)
        self.assertGreater(days[0]["date"], d["current"]["time"][:10])           # ninguno es hoy
        hi, lo = weather.today_range(d)
        self.assertGreaterEqual(hi, lo)

    def test_bad_response_raises(self):
        for raw in ({}, {"current": {}}, {"error": True}):
            with self.assertRaises(weather.WeatherError):
                weather.parse_forecast(raw, 0, 0)

    def test_units(self):
        self.assertEqual(weather.fmt_temp(0, "f"), "32°")
        self.assertEqual(weather.fmt_temp(100, "f"), "212°")
        self.assertEqual(weather.fmt_temp(21.6, "c"), "22°")
        self.assertEqual(weather.fmt_temp(None, "c"), "–°")
        self.assertEqual(weather.fmt_wind(100, "c"), "100 km/h")
        self.assertEqual(weather.fmt_wind(100, "f"), "62 mph")
        self.assertEqual(weather.compass(0), "N")
        self.assertEqual(weather.compass(359), "N")
        self.assertEqual(weather.compass(225), "SO")

    def test_codes_all_have_icons(self):
        from clima_glass import icons
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 64, 64)
        for code in list(weather.WMO) + [999]:
            kind, text = weather.describe(code)
            for day in (True, False):
                icons.draw(cairo.Context(surf), kind, 0, 0, 64, day)
            self.assertTrue(text)

    def test_age_text(self):
        now = 10_000_000
        self.assertEqual(weather.age_text(now - 10, now), "hace un momento")
        self.assertEqual(weather.age_text(now - 300, now), "hace 5 min")
        self.assertEqual(weather.age_text(now - 7200, now), "hace 2 h")

    def test_weekday(self):
        self.assertEqual(weather.weekday_name("2026-12-17"), "Jue")
        self.assertEqual(weather.weekday_name("2026-12-18", tomorrow=True), "Mañana")

    def test_cache_roundtrip_and_location_mismatch(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "w.json")
            d = sample()
            weather.save_cache(d, p)
            self.assertIsNotNone(weather.load_cache(19.4326, -99.1332, p))
            self.assertIsNone(weather.load_cache(40.4, -3.7, p))         # otra ciudad: no se reutiliza
            with open(p, "w") as f:
                f.write("{roto")
            self.assertIsNone(weather.load_cache(19.4326, -99.1332, p))  # caché corrupta: se ignora

    def test_network_failure_is_weather_error(self):
        orig = weather.FORECAST_URL
        weather.FORECAST_URL = "http://127.0.0.1:9/nada"                 # puerto cerrado
        try:
            with self.assertRaises(weather.WeatherError):
                weather.fetch(0, 0)
        finally:
            weather.FORECAST_URL = orig


class ConfigTests(unittest.TestCase):
    def test_sanitizes_garbage(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "c.json")
            with open(p, "w") as f:
                json.dump({"opacity": 9999, "blur": "x", "scale": 5, "units": "k", "theme": "rojo",
                           "lat": 500, "x": "a", "city": 5}, f)
            c = Config(p)
            self.assertEqual(c["opacity"], 100)
            self.assertEqual(c["blur"], DEFAULTS["blur"])
            self.assertEqual(c["scale"], 60)
            self.assertEqual(c["units"], "c")
            self.assertEqual(c["theme"], "auto")
            self.assertEqual(c["lat"], 90.0)
            self.assertIsNone(c["x"])
            self.assertEqual(c["city"], "5")

    def test_missing_and_corrupt_files(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(Config(os.path.join(t, "no.json")).data, DEFAULTS)
            p = os.path.join(t, "c.json")
            with open(p, "w") as f:
                f.write("[1, 2")
            self.assertEqual(Config(p).data, DEFAULTS)

    def test_save_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "sub", "c.json")
            c = Config(p)
            c.update(city="Lima", opacity=10, x=5, y=6)
            c.save()
            c2 = Config(p)
            self.assertEqual((c2["city"], c2["opacity"], c2["x"], c2["y"]), ("Lima", 10, 5, 6))


class BackdropTests(unittest.TestCase):
    def test_blur_keeps_flat_color(self):
        w, h = 20, 14
        chans = [[100.0] * (w * h) for _ in range(3)]
        backdrop.blur_channels(chans, w, h, 2.0)
        self.assertTrue(all(abs(v - 100) < 1e-6 for c in chans for v in c))

    def test_blur_smooths_edge(self):
        w, h = 30, 6
        ch = [0.0 if x < 15 else 255.0 for _ in range(h) for x in range(w)]
        out = backdrop.blur_channels([ch, list(ch), list(ch)], w, h, 3.0)
        row = out[0][:w]
        self.assertTrue(all(a <= b + 1e-9 for a, b in zip(row, row[1:])))     # sigue siendo monótono
        self.assertTrue(0 < row[14] < 255 and 0 < row[15] < 255)               # el borde se suavizó

    def test_blur_rgb_luminance(self):
        px = bytes([255, 255, 255] * 16)
        out, lum = backdrop.blur_rgb(px, 4, 4, 1.0, 12, 3)
        self.assertAlmostEqual(lum, 1.0, places=3)
        self.assertEqual(len(out), 4 * 4 * 4)

    def test_theme_hysteresis(self):
        self.assertEqual(render.resolve_theme("dark", 0.99), "dark")
        self.assertEqual(render.resolve_theme("auto", 0.9), "light")
        self.assertEqual(render.resolve_theme("auto", 0.2), "dark")
        self.assertEqual(render.resolve_theme("auto", 0.56, "light"), "light")   # no parpadea cerca del umbral
        self.assertEqual(render.resolve_theme("auto", 0.56, "dark"), "dark")


class RenderTests(unittest.TestCase):
    def _draw(self, cfg, data, theme="dark", error=None, bd=None):
        w, h = render.window_size(cfg["scale"])
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        render.draw(cairo.Context(surf), render.State(cfg, data, bd, theme, error))
        return surf, w, h

    def test_draw_variants_and_transparency(self):
        d = sample()
        cfg = Config(os.devnull)
        for theme in ("dark", "light"):
            for units in ("c", "f"):
                for scale in (60, 100, 160):
                    cfg.update(units=units, scale=scale, theme=theme)
                    surf, w, h = self._draw(cfg, d, theme)
                    data = surf.get_data()
                    self.assertEqual(data[3], 0)                          # la esquina es transparente
                    cx, cy = w // 2, h // 2
                    self.assertGreater(data[(cy * w + cx) * 4 + 3], 0)    # el centro tiene cristal
        self._draw(cfg, None, "dark")                                      # cargando
        self._draw(cfg, None, "dark", error="sin red")                     # sin datos y sin red
        self._draw(cfg, d, "dark", error="sin red")                        # con datos viejos y sin red


if __name__ == "__main__":
    unittest.main()
