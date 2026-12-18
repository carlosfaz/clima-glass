"""Ubicación automática por IP: ciudad, coordenadas y zona horaria de donde estás conectado ahora.

Se usa desde el dispatcher de NetworkManager (`clima-glass --locate`) y al arrancar. No importa GTK,
así que puede ejecutarse sin pantalla. Solo actúa si el ajuste «Ubicación automática» está activado.
"""
import json
import math
import sys
import time
import urllib.request

from . import __version__
from .config import Config

MIN_MOVE_KM = 8          # la geolocalización por IP es imprecisa: no cambiar de ciudad por ruido


def _get(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "clima-glass/%s" % __version__})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _ipapi(raw):
    if raw.get("error") or raw.get("latitude") is None:
        raise ValueError(raw.get("reason", "sin datos"))
    return {"name": raw["city"], "region": ", ".join(p for p in (raw.get("region"), raw.get("country_name")) if p),
            "lat": float(raw["latitude"]), "lon": float(raw["longitude"]), "tz": raw.get("timezone", "")}


def _ipwho(raw):
    if not raw.get("success", True) or raw.get("latitude") is None:
        raise ValueError(raw.get("message", "sin datos"))
    tz = raw.get("timezone")
    return {"name": raw["city"], "region": ", ".join(p for p in (raw.get("region"), raw.get("country")) if p),
            "lat": float(raw["latitude"]), "lon": float(raw["longitude"]),
            "tz": tz.get("id", "") if isinstance(tz, dict) else (tz or "")}


SERVICES = (("https://ipapi.co/json/", _ipapi), ("https://ipwho.is/", _ipwho))


def locate():
    """Devuelve {name, region, lat, lon, tz} o lanza RuntimeError si ningún servicio responde."""
    errors = []
    for url, parse in SERVICES:
        try:
            return parse(_get(url))
        except Exception as e:
            errors.append("%s: %s" % (url.split("/")[2], getattr(e, "reason", e)))
    raise RuntimeError("; ".join(errors))


def distance_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def apply(cfg, found):
    """Aplica la ubicación encontrada a la configuración. True si la ciudad cambió de verdad."""
    cfg.update(tz=found["tz"])
    moved = distance_km(cfg["lat"], cfg["lon"], found["lat"], found["lon"]) >= MIN_MOVE_KM
    if moved:
        cfg.update(city=found["name"], region=found["region"], lat=found["lat"], lon=found["lon"])
    cfg.save()
    return moved


def cli(argv=None, attempts=6, delay=10):
    argv = sys.argv[1:] if argv is None else argv
    cfg = Config()
    if not cfg["auto_location"] and "--force" not in argv:
        print("Ubicación automática desactivada (actívala en Ajustes).")
        return 0
    last = None
    for i in range(attempts):          # al conectarse, la red tarda unos segundos en servir de verdad
        try:
            found = locate()
            break
        except RuntimeError as e:
            last = e
            if i < attempts - 1:
                time.sleep(delay)
    else:
        print("No se pudo obtener la ubicación: %s" % last, file=sys.stderr)
        return 1
    cfg = Config()                     # releer: el usuario pudo cambiar ajustes mientras esperábamos
    if not cfg["auto_location"] and "--force" not in argv:
        return 0
    moved = apply(cfg, found)
    print("%s: %s (%s) %s" % ("Ubicación actualizada" if moved else "Sin cambios", found["name"], found["region"], found["tz"]))
    return 0
