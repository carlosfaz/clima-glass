"""Configuración persistente (JSON en ~/.config/clima-glass/config.json)."""
import json
import os
import tempfile

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "clima-glass")
CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "clima-glass")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

DEFAULTS = {
    "city": "Ciudad de México",
    "region": "México",          # texto secundario bajo la ciudad
    "lat": 19.4326,
    "lon": -99.1332,
    "units": "c",                # "c" o "f"
    "refresh_min": 30,           # minutos entre actualizaciones
    "theme": "auto",             # "auto" (según el fondo), "dark", "light"
    "opacity": 40,               # 0-100: cuánto tinte tiene el cristal (menos = más transparente)
    "blur": 60,                  # 0-100: intensidad del desenfoque
    "scale": 90,                 # 60-160 (%): tamaño del widget
    "auto_location": False,      # fijar la ciudad según la IP cada vez que se conecta a internet
    "tz": "",                    # zona horaria detectada por la ubicación automática (informativa)
    "sky_tint": True,            # tinte sutil según el clima
    "x": None,                   # posición guardada (esquina del panel de cristal)
    "y": None,
}

LIMITS = {"opacity": (0, 100), "blur": (0, 100), "scale": (60, 160), "refresh_min": (5, 720)}
THEMES = ("auto", "dark", "light")
REFRESH_CHOICES = (15, 30, 60, 120, 240)


def _clean(cfg):
    """Corrige valores fuera de rango o de tipo equivocado para que nunca rompan el dibujo."""
    out = dict(DEFAULTS)
    for k, default in DEFAULTS.items():
        v = cfg.get(k, default)
        if k in LIMITS:
            try:
                lo, hi = LIMITS[k]
                v = max(lo, min(hi, int(v)))
            except (TypeError, ValueError):
                v = default
        elif k in ("lat", "lon"):
            try:
                v = float(v)
            except (TypeError, ValueError):
                v = default
        elif k == "units":
            v = v if v in ("c", "f") else "c"
        elif k == "theme":
            v = v if v in THEMES else "auto"
        elif k in ("sky_tint", "auto_location"):
            v = bool(v)
        elif k in ("x", "y"):
            v = int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        elif k in ("city", "region", "tz"):
            v = str(v)
        out[k] = v
    out["lat"] = max(-90.0, min(90.0, out["lat"]))
    out["lon"] = max(-180.0, min(180.0, out["lon"]))
    return out


class Config:
    def __init__(self, path=CONFIG_PATH):
        self.path = path
        self.data = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            self.data = _clean(raw if isinstance(raw, dict) else {})
        except (OSError, ValueError):
            self.data = dict(DEFAULTS)

    def save(self):
        """Escritura atómica: un corte de luz no deja el JSON a medias."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path), suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def __getitem__(self, k):
        return self.data[k]

    def update(self, **kw):
        self.data = _clean({**self.data, **kw})
