import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from clima_glass import locate
from clima_glass.config import Config

IPAPI = {"city": "Guadalajara", "region": "Jalisco", "country_name": "México", "latitude": 20.67, "longitude": -103.35, "timezone": "America/Mexico_City"}
IPWHO = {"success": True, "city": "Lima", "region": "Lima", "country": "Perú", "latitude": -12.04, "longitude": -77.04, "timezone": {"id": "America/Lima"}}


class LocateTests(unittest.TestCase):
    def test_parsers(self):
        self.assertEqual(locate._ipapi(IPAPI)["name"], "Guadalajara")
        self.assertEqual(locate._ipapi(IPAPI)["region"], "Jalisco, México")
        self.assertEqual(locate._ipwho(IPWHO)["tz"], "America/Lima")
        with self.assertRaises(ValueError):
            locate._ipapi({"error": True, "reason": "RateLimited"})
        with self.assertRaises(ValueError):
            locate._ipwho({"success": False, "message": "x"})

    def test_fallback_to_second_service(self):
        def fake(url, timeout=10):
            if "ipapi" in url:
                raise OSError("caído")
            return IPWHO
        with mock.patch.object(locate, "_get", fake):
            self.assertEqual(locate.locate()["name"], "Lima")

    def test_all_services_down(self):
        with mock.patch.object(locate, "_get", side_effect=OSError("sin red")):
            with self.assertRaises(RuntimeError):
                locate.locate()

    def test_apply_ignores_ip_noise_but_follows_real_moves(self):
        with tempfile.TemporaryDirectory() as t:
            cfg = Config(os.path.join(t, "c.json"))
            cfg.update(city="Ciudad de México", lat=19.43, lon=-99.13)
            near = {"name": "Otra colonia", "region": "", "lat": 19.45, "lon": -99.15, "tz": "America/Mexico_City"}
            self.assertFalse(locate.apply(cfg, near))
            self.assertEqual(cfg["city"], "Ciudad de México")
            self.assertEqual(cfg["tz"], "America/Mexico_City")
            self.assertTrue(locate.apply(cfg, {"name": "Guadalajara", "region": "Jalisco, México", "lat": 20.67, "lon": -103.35, "tz": "America/Mexico_City"}))
            self.assertEqual(Config(os.path.join(t, "c.json"))["city"], "Guadalajara")     # quedó guardado

    def test_cli_does_nothing_when_disabled(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(locate, "Config", lambda: Config(os.path.join(t, "c.json"))), \
                mock.patch.object(locate, "locate", side_effect=AssertionError("no debe consultar la red")):
            self.assertEqual(locate.cli([]), 0)

    def test_cli_retries_until_network_is_up(self):
        calls = []
        def flaky():
            calls.append(1)
            if len(calls) < 3:
                raise RuntimeError("aún sin red")
            return {"name": "Guadalajara", "region": "", "lat": 20.67, "lon": -103.35, "tz": "x"}
        with tempfile.TemporaryDirectory() as t:
            c = Config(os.path.join(t, "c.json")); c.update(auto_location=True); c.save()
            with mock.patch.object(locate, "Config", lambda: Config(os.path.join(t, "c.json"))), \
                    mock.patch.object(locate, "locate", flaky), mock.patch.object(locate.time, "sleep"):
                self.assertEqual(locate.cli([], attempts=5, delay=0), 0)
                self.assertEqual(len(calls), 3)
                self.assertEqual(Config(os.path.join(t, "c.json"))["city"], "Guadalajara")
            with mock.patch.object(locate, "Config", lambda: Config(os.path.join(t, "c.json"))), \
                    mock.patch.object(locate, "locate", side_effect=RuntimeError("x")), mock.patch.object(locate.time, "sleep"):
                self.assertEqual(locate.cli([], attempts=2, delay=0), 1)       # sin red: falla sin romper nada


if __name__ == "__main__":
    unittest.main()
