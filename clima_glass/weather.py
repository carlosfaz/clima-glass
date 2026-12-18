"""Open-Meteo: pronóstico, búsqueda de ciudades y caché local. Sin claves de API.

Todos los datos se guardan en unidades métricas (°C, km/h) y se convierten al mostrarlos,
así cambiar entre °C y °F es instantáneo y no obliga a descargar nada.
"""
import json
import os
import time
import urllib.parse
import urllib.request

from . import __version__
from .config import CACHE_DIR

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
CACHE_PATH = os.path.join(CACHE_DIR, "weather.json")
USER_AGENT = "clima-glass/%s" % __version__


class WeatherError(Exception):
    pass


# Código WMO -> (icono, texto). Los iconos los dibuja icons.py.
WMO = {
    0: ("clear", "Despejado"),
    1: ("clear", "Mayormente despejado"),
    2: ("partly", "Parcialmente nublado"),
    3: ("cloud", "Nublado"),
    45: ("fog", "Niebla"), 48: ("fog", "Niebla escarchada"),
    51: ("drizzle", "Llovizna ligera"), 53: ("drizzle", "Llovizna"), 55: ("drizzle", "Llovizna intensa"),
    56: ("drizzle", "Llovizna helada"), 57: ("drizzle", "Llovizna helada"),
    61: ("rain", "Lluvia ligera"), 63: ("rain", "Lluvia"), 65: ("rain", "Lluvia fuerte"),
    66: ("rain", "Lluvia helada"), 67: ("rain", "Lluvia helada fuerte"),
    71: ("snow", "Nieve ligera"), 73: ("snow", "Nieve"), 75: ("snow", "Nieve fuerte"), 77: ("snow", "Granizo fino"),
    80: ("rain", "Chubascos"), 81: ("rain", "Chubascos fuertes"), 82: ("rain", "Chubascos violentos"),
    85: ("snow", "Chubascos de nieve"), 86: ("snow", "Chubascos de nieve"),
    95: ("thunder", "Tormenta"), 96: ("thunder", "Tormenta con granizo"), 99: ("thunder", "Tormenta fuerte con granizo"),
}


def describe(code):
    """(icono, texto) para un código WMO; los desconocidos se muestran como nublado."""
    return WMO.get(code, ("cloud", "Nublado"))


# ------------------------------------------------------------------ unidades
def convert_temp(c, units):
    if c is None:
        return None
    return c * 9 / 5 + 32 if units == "f" else c


def fmt_temp(c, units):
    v = convert_temp(c, units)
    return "–°" if v is None else "%d°" % round(v)


def fmt_wind(kmh, units):
    if kmh is None:
        return "–"
    return "%d mph" % round(kmh * 0.621371) if units == "f" else "%d km/h" % round(kmh)


def compass(deg):
    if deg is None:
        return ""
    return ("N", "NE", "E", "SE", "S", "SO", "O", "NO")[int((deg % 360) / 45 + 0.5) % 8]


# ------------------------------------------------------------------ red
def _get_json(url, params, timeout=12):
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:                      # red caída, DNS, HTTP 5xx, JSON roto...
        raise WeatherError(str(getattr(e, "reason", e)) or e.__class__.__name__)


def parse_forecast(raw, lat, lon):
    """Convierte la respuesta de Open-Meteo a nuestra estructura plana. Lanza WeatherError si falta algo esencial."""
    try:
        cur = raw["current"]
        hourly, daily = raw["hourly"], raw["daily"]
        data = {
            "fetched_at": time.time(),
            "lat": lat, "lon": lon,
            "tz": raw.get("timezone", ""),
            "current": {
                "time": cur["time"],
                "temp": cur["temperature_2m"],
                "feels": cur.get("apparent_temperature"),
                "humidity": cur.get("relative_humidity_2m"),
                "wind": cur.get("wind_speed_10m"),
                "wind_dir": cur.get("wind_direction_10m"),
                "code": int(cur.get("weather_code", 3)),
                "is_day": bool(cur.get("is_day", 1)),
            },
            "hourly": [
                {"time": t, "temp": hourly["temperature_2m"][i],
                 "code": int(hourly["weather_code"][i] if hourly["weather_code"][i] is not None else 3),
                 "is_day": bool(hourly["is_day"][i]),
                 "pop": (hourly.get("precipitation_probability") or [None] * len(hourly["time"]))[i]}
                for i, t in enumerate(hourly["time"])
            ],
            "daily": [
                {"date": d, "code": int(daily["weather_code"][i] if daily["weather_code"][i] is not None else 3),
                 "tmax": daily["temperature_2m_max"][i], "tmin": daily["temperature_2m_min"][i],
                 "pop": (daily.get("precipitation_probability_max") or [None] * len(daily["time"]))[i]}
                for i, d in enumerate(daily["time"])
            ],
        }
    except (KeyError, IndexError, TypeError, ValueError) as e:
        raise WeatherError("respuesta inesperada del servidor (%s)" % e)
    if not data["daily"] or not data["hourly"]:
        raise WeatherError("el servidor no devolvió pronóstico")
    return data


def fetch(lat, lon):
    raw = _get_json(FORECAST_URL, {
        "latitude": "%.4f" % lat, "longitude": "%.4f" % lon,
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,weather_code,wind_speed_10m,wind_direction_10m",
        "hourly": "temperature_2m,weather_code,is_day,precipitation_probability",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto", "forecast_days": 7, "wind_speed_unit": "kmh", "temperature_unit": "celsius",
    })
    if isinstance(raw, dict) and raw.get("error"):
        raise WeatherError(str(raw.get("reason", "error del servidor")))
    return parse_forecast(raw, lat, lon)


def search_cities(name, count=8):
    """Busca ciudades por nombre. Devuelve [{name, region, lat, lon}]."""
    name = name.strip()
    if len(name) < 2:
        return []
    raw = _get_json(GEOCODE_URL, {"name": name, "count": count, "language": "es", "format": "json"})
    out = []
    for r in raw.get("results") or []:
        try:
            parts = [p for p in (r.get("admin1"), r.get("country")) if p]
            out.append({"name": r["name"], "region": ", ".join(parts), "lat": float(r["latitude"]), "lon": float(r["longitude"])})
        except (KeyError, TypeError, ValueError):
            continue
    return out


# ------------------------------------------------------------------ caché
def load_cache(lat, lon, path=None):
    """Datos guardados si son de la misma ubicación; None si no hay o no coinciden."""
    path = path or CACHE_PATH
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if abs(d["lat"] - lat) < 0.01 and abs(d["lon"] - lon) < 0.01 and d["daily"] and d["hourly"]:
            return d
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def save_cache(data, path=None):
    path = path or CACHE_PATH
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except OSError:
        pass


# ------------------------------------------------------------------ vistas derivadas
DAYS_ES = ("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")


def next_hours(data, n=6):
    """Hora actual + las siguientes n-1, según la hora local del lugar (no la del PC)."""
    now = data["current"]["time"][:13]          # 'YYYY-MM-DDTHH'
    hours = data["hourly"]
    start = next((i for i, h in enumerate(hours) if h["time"][:13] >= now), 0)
    return hours[start:start + n]


def next_days(data, n=5):
    """Los n días que siguen a hoy (el de hoy ya va en la cabecera)."""
    today = data["current"]["time"][:10]
    days = [d for d in data["daily"] if d["date"] > today]
    return days[:n]


def today_range(data):
    today = data["current"]["time"][:10]
    d = next((d for d in data["daily"] if d["date"] == today), data["daily"][0])
    return d["tmax"], d["tmin"]


def weekday_name(date_iso, tomorrow=False):
    import datetime
    if tomorrow:
        return "Mañana"
    y, m, d = (int(p) for p in date_iso.split("-"))
    return DAYS_ES[datetime.date(y, m, d).weekday()]


def age_text(fetched_at, now=None):
    s = max(0, (now if now is not None else time.time()) - fetched_at)
    if s < 90:
        return "hace un momento"
    m = int(s // 60)
    if m < 60:
        return "hace %d min" % m
    h = m // 60
    if h < 24:
        return "hace %d h" % h
    return "hace %d d" % (h // 24)
