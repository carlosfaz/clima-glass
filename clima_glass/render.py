"""Dibujo del widget. No depende de ninguna ventana: recibe un contexto Cairo y un estado,
así se puede probar y volcar a PNG sin pantalla.

Las coordenadas son "base" (el widget mide BASE_W x BASE_H); el tamaño real se logra escalando el contexto.
"""
import math
import time

import cairo
import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo

from . import icons, weather

BASE_W = 340
BASE_H = 528
SHADOW = 16                 # margen para la sombra, en unidades base
RADIUS = 28
PAD = 18
FONT = "Inter, SF Pro Display, Lato, Cantarell, Noto Sans, DejaVu Sans"

# paleta por tema: texto, texto secundario, tarjeta interior, borde de tarjeta, tinte base del cristal
THEMES = {
    "dark": dict(text=(1, 1, 1, 0.97), sub=(1, 1, 1, 0.62), card=(1, 1, 1, 0.075), card_edge=(1, 1, 1, 0.10),
                 tint=(0.07, 0.09, 0.13), line=(1, 1, 1, 0.14), bar_bg=(1, 1, 1, 0.16)),
    "light": dict(text=(0.07, 0.08, 0.10, 0.94), sub=(0.07, 0.08, 0.10, 0.58), card=(1, 1, 1, 0.34), card_edge=(1, 1, 1, 0.5),
                  tint=(0.97, 0.98, 1.0), line=(0, 0, 0, 0.12), bar_bg=(0, 0, 0, 0.10)),
}

# tinte del cielo (color, intensidad máx.) por tipo de clima, de día y de noche
SKY = {
    ("clear", True): (0.20, 0.55, 1.00), ("clear", False): (0.20, 0.18, 0.50),
    ("partly", True): (0.30, 0.55, 0.90), ("partly", False): (0.22, 0.24, 0.50),
    ("cloud", True): (0.45, 0.52, 0.62), ("cloud", False): (0.25, 0.28, 0.38),
    ("fog", True): (0.55, 0.60, 0.66), ("fog", False): (0.30, 0.33, 0.40),
    ("drizzle", True): (0.30, 0.42, 0.60), ("drizzle", False): (0.20, 0.26, 0.40),
    ("rain", True): (0.25, 0.36, 0.55), ("rain", False): (0.16, 0.22, 0.38),
    ("snow", True): (0.55, 0.68, 0.85), ("snow", False): (0.30, 0.38, 0.55),
    ("thunder", True): (0.28, 0.25, 0.48), ("thunder", False): (0.18, 0.15, 0.36),
}


def rrect(cr, x, y, w, h, r):
    r = max(0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def text(cr, s, x, y, size, color, weight=Pango.Weight.NORMAL, width=None, align="left", spacing=0):
    """Dibuja texto con Pango. Devuelve (ancho, alto) en píxeles base. `y` es el borde superior."""
    lay = PangoCairo.create_layout(cr)
    fd = Pango.FontDescription.from_string(FONT)
    fd.set_absolute_size(size * Pango.SCALE)
    fd.set_weight(weight)
    lay.set_font_description(fd)
    if spacing:
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_letter_spacing_new(int(spacing * Pango.SCALE)))
        lay.set_attributes(attrs)
    lay.set_text(s, -1)
    if width is not None:
        lay.set_width(int(width * Pango.SCALE))
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        lay.set_alignment({"left": Pango.Alignment.LEFT, "center": Pango.Alignment.CENTER,
                           "right": Pango.Alignment.RIGHT}[align])
    w, h = lay.get_pixel_size()
    cr.move_to(x, y)
    cr.set_source_rgba(*color)
    PangoCairo.show_layout(cr, lay)
    cr.new_path()
    return w, h


def resolve_theme(setting, luminance, previous=None):
    """'auto' elige claro u oscuro según lo claro que sea el fondo detrás del cristal (con histéresis)."""
    if setting in ("dark", "light"):
        return setting
    if luminance is None:
        return previous or "dark"
    if previous == "light":
        return "dark" if luminance < 0.50 else "light"
    return "light" if luminance > 0.62 else "dark"


class State:
    """Todo lo que hace falta para dibujar un fotograma."""
    def __init__(self, cfg, data=None, backdrop=None, theme="dark", error=None, loading=False,
                 win_pos=(0, 0), now=None, fade=1.0, old_backdrop=None):
        self.cfg = cfg                  # Config o dict
        self.data = data
        self.backdrop = backdrop        # backdrop.Blurred o None
        self.old_backdrop = old_backdrop
        self.fade = fade                # 0..1: progreso del fundido entre dos fondos
        self.theme = theme
        self.error = error
        self.loading = loading
        self.win_pos = win_pos          # posición de la ventana en pantalla (para alinear el fondo)
        self.now = now if now is not None else time.time()


def window_size(scale_pct):
    s = scale_pct / 100.0
    return int((BASE_W + 2 * SHADOW) * s), int((BASE_H + 2 * SHADOW) * s)


def draw(cr, st):
    cfg = st.cfg
    s = cfg["scale"] / 100.0
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.set_source_rgba(0, 0, 0, 0)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_OVER)
    cr.scale(s, s)
    cr.translate(SHADOW, SHADOW)
    pal = THEMES[st.theme]
    _glass(cr, st, pal, s)
    rrect(cr, 0, 0, BASE_W, BASE_H, RADIUS)
    cr.clip()
    if st.data is None:
        _placeholder(cr, st, pal)
    else:
        _content(cr, st, pal)


# ------------------------------------------------------------------ cristal
def _glass(cr, st, pal, s):
    cfg = st.cfg
    op = cfg["opacity"] / 100.0
    # --- sombra suave
    for i in range(SHADOW, 0, -2):
        rrect(cr, -i * 0.4, i * 0.25 - i * 0.2 + 2, BASE_W + i * 0.8, BASE_H + i * 0.8, RADIUS + i * 0.4)
        cr.set_source_rgba(0, 0, 0, 0.05 * (1 - i / (SHADOW + 1)) + 0.004)
        cr.fill()
    cr.save()
    rrect(cr, 0, 0, BASE_W, BASE_H, RADIUS)
    cr.clip()
    # --- 1) fondo de pantalla desenfocado (o un degradado si no se pudo leer)
    drawn = False
    for b, a in ((st.old_backdrop, 1.0), (st.backdrop, st.fade if st.old_backdrop else 1.0)):
        if b is None:
            continue
        cr.save()
        # El fondo está en coordenadas de pantalla; el origen actual es la esquina del panel, que está
        # SHADOW unidades base dentro de la ventana. Así el fondo se queda fijo al escritorio al arrastrar.
        cr.translate((b.ox - st.win_pos[0]) / s - SHADOW, (b.oy - st.win_pos[1]) / s - SHADOW)
        cr.scale(b.scale / s, b.scale / s)
        cr.set_source_surface(b.surface, 0, 0)
        p = cr.get_source()
        p.set_filter(cairo.FILTER_BILINEAR)
        p.set_extend(cairo.EXTEND_PAD)
        cr.paint_with_alpha(a)
        cr.restore()
        drawn = True
    if not drawn:
        g = cairo.LinearGradient(0, 0, 0, BASE_H)
        base = (0.25, 0.32, 0.45) if st.theme == "dark" else (0.80, 0.86, 0.94)
        g.add_color_stop_rgb(0, *base)
        g.add_color_stop_rgb(1, base[0] * 0.7, base[1] * 0.7, base[2] * 0.75)
        cr.set_source(g)
        cr.paint()
    # --- 2) tinte del cristal (la "opacidad")
    t = pal["tint"]
    cr.set_source_rgba(t[0], t[1], t[2], 0.10 + 0.80 * op)
    cr.paint()
    # --- 3) tinte del cielo según el clima
    if cfg["sky_tint"] and st.data is not None:
        kind, _ = weather.describe(st.data["current"]["code"])
        c = SKY.get((kind, st.data["current"]["is_day"]), (0.3, 0.4, 0.6))
        g = cairo.LinearGradient(0, 0, BASE_W * 0.35, BASE_H)
        k = 0.30 if st.theme == "dark" else 0.22
        g.add_color_stop_rgba(0, c[0], c[1], c[2], k)
        g.add_color_stop_rgba(0.55, c[0], c[1], c[2], k * 0.35)
        g.add_color_stop_rgba(1, c[0], c[1], c[2], k * 0.05)
        cr.set_source(g)
        cr.paint()
    # --- 4) brillo superior, como luz cayendo sobre el vidrio
    g = cairo.LinearGradient(0, 0, 0, BASE_H * 0.5)
    g.add_color_stop_rgba(0, 1, 1, 1, 0.20 if st.theme == "dark" else 0.35)
    g.add_color_stop_rgba(0.5, 1, 1, 1, 0.03)
    g.add_color_stop_rgba(1, 1, 1, 1, 0.0)
    cr.set_source(g)
    cr.paint()
    cr.restore()
    # --- 5) borde: un hilo de luz más fuerte arriba-izquierda y abajo-derecha
    rrect(cr, 0.5, 0.5, BASE_W - 1, BASE_H - 1, RADIUS - 0.5)
    g = cairo.LinearGradient(0, 0, BASE_W, BASE_H)
    g.add_color_stop_rgba(0, 1, 1, 1, 0.65 if st.theme == "dark" else 0.9)
    g.add_color_stop_rgba(0.35, 1, 1, 1, 0.14)
    g.add_color_stop_rgba(0.7, 1, 1, 1, 0.08)
    g.add_color_stop_rgba(1, 1, 1, 1, 0.38 if st.theme == "dark" else 0.6)
    cr.set_source(g)
    cr.set_line_width(1.2)
    cr.stroke()
    rrect(cr, 1.7, 1.7, BASE_W - 3.4, BASE_H - 3.4, RADIUS - 1.7)       # reborde interior casi invisible
    cr.set_source_rgba(1, 1, 1, 0.04)
    cr.set_line_width(1)
    cr.stroke()


def _card(cr, pal, x, y, w, h, r=18):
    rrect(cr, x, y, w, h, r)
    cr.set_source_rgba(*pal["card"])
    cr.fill_preserve()
    cr.set_source_rgba(*pal["card_edge"])
    cr.set_line_width(0.8)
    cr.stroke()


def _caps(cr, pal, label, x, y):
    text(cr, label.upper(), x, y, 9.5, pal["sub"], Pango.Weight.BOLD, spacing=0.6)


# ------------------------------------------------------------------ contenido
def _content(cr, st, pal):
    cfg, data, u = st.cfg, st.data, st.cfg["units"]
    cur = data["current"]
    kind, label = weather.describe(cur["code"])
    tmax, tmin = weather.today_range(data)
    W = BASE_W

    # --- cabecera
    text(cr, cfg["city"], PAD, 13, 23, pal["text"], Pango.Weight.SEMIBOLD, width=W - PAD * 2 - 84)
    if cfg["region"]:
        text(cr, cfg["region"], PAD, 44, 13, pal["sub"], width=W - PAD * 2 - 84)
    text(cr, weather.fmt_temp(cur["temp"], u), PAD - 1, 68, 60, pal["text"], Pango.Weight.BOLD)
    icons.draw(cr, kind, W - PAD - 78, 14, 78, cur["is_day"])
    text(cr, label, PAD, 138 - 1, 13.5, pal["text"], Pango.Weight.SEMIBOLD, width=W - PAD * 2, align="left")
    hl = "Máx %s   Mín %s" % (weather.fmt_temp(tmax, u), weather.fmt_temp(tmin, u))
    text(cr, hl, W - PAD - 160, 100, 12.5, pal["sub"], width=160, align="right")

    # --- por horas
    y = 162
    _card(cr, pal, 10, y, W - 20, 94)
    _caps(cr, pal, "Próximas horas", 22, y + 9)
    hours = weather.next_hours(data, 6)
    colw = (W - 20 - 12) / 6.0
    for i, h in enumerate(hours):
        cx = 10 + 6 + colw * i + colw / 2
        hk, _ = weather.describe(h["code"])
        name = "Ahora" if i == 0 else "%d h" % int(h["time"][11:13])
        text(cr, name, cx - colw / 2, y + 27, 11, pal["sub"] if i else pal["text"],
             Pango.Weight.MEDIUM if i == 0 else Pango.Weight.NORMAL, width=colw, align="center")
        icons.draw(cr, hk, cx - 15, y + 42, 30, h["is_day"])
        text(cr, weather.fmt_temp(h["temp"], u), cx - colw / 2, y + 72, 13, pal["text"], Pango.Weight.MEDIUM,
             width=colw, align="center")

    # --- próximos 5 días
    y = 262
    days = weather.next_days(data, 5)
    _card(cr, pal, 10, y, W - 20, 30 + 27 * 5 + 4)
    _caps(cr, pal, "Próximos 5 días", 22, y + 9)
    lo = min([d["tmin"] for d in days] + [tmin]) if days else tmin
    hi = max([d["tmax"] for d in days] + [tmax]) if days else tmax
    span = max(1.0, hi - lo)
    bx0, bx1 = 196, W - 74
    for i, d in enumerate(days):
        ry = y + 30 + 27 * i
        if i:
            cr.move_to(22, ry - 1.5)
            cr.line_to(W - 22, ry - 1.5)
            cr.set_source_rgba(*pal["line"])
            cr.set_line_width(0.6)
            cr.stroke()
        dk, _ = weather.describe(d["code"])
        text(cr, weather.weekday_name(d["date"], i == 0), 22, ry + 3.5, 13.5, pal["text"], Pango.Weight.MEDIUM, width=70)
        icons.draw(cr, dk, 80, ry - 0.5, 24, True)
        pop = d.get("pop")
        if pop is not None and pop >= 20 and dk in ("rain", "drizzle", "thunder", "snow", "cloud", "partly", "fog"):
            text(cr, "%d%%" % pop, 108, ry + 3.5, 13.5, (0.35, 0.76, 1.0, 1.0), Pango.Weight.MEDIUM, width=38)
        text(cr, weather.fmt_temp(d["tmin"], u), bx0 - 38, ry + 3.5, 13.5, pal["sub"], width=34, align="right")
        # barra de rango
        cr.save()
        rrect(cr, bx0, ry + 11, bx1 - bx0, 4.5, 2.25)
        cr.set_source_rgba(*pal["bar_bg"])
        cr.fill()
        a = bx0 + (d["tmin"] - lo) / span * (bx1 - bx0)
        b = bx0 + (d["tmax"] - lo) / span * (bx1 - bx0)
        b = max(b, a + 6)
        g = cairo.LinearGradient(a, 0, b, 0)
        g.add_color_stop_rgb(0, *_temp_color(d["tmin"]))
        g.add_color_stop_rgb(1, *_temp_color(d["tmax"]))
        rrect(cr, a, ry + 11, b - a, 4.5, 2.25)
        cr.set_source(g)
        cr.fill()
        cr.restore()
        text(cr, weather.fmt_temp(d["tmax"], u), bx1 + 8, ry + 3.5, 13.5, pal["text"], Pango.Weight.MEDIUM, width=40, align="right")

    # --- sensación / humedad / viento
    y = 262 + 30 + 27 * 5 + 4 + 8
    _card(cr, pal, 10, y, W - 20, 58)
    cw = (W - 20) / 3.0
    wind = weather.fmt_wind(cur["wind"], u)
    comp = weather.compass(cur.get("wind_dir"))
    items = (("Sensación", weather.fmt_temp(cur["feels"], u)),
             ("Humedad", "–" if cur["humidity"] is None else "%d%%" % round(cur["humidity"])),
             ("Viento", wind))
    for i, (lab, val) in enumerate(items):
        x0 = 10 + cw * i
        if i:
            cr.move_to(x0, y + 12)
            cr.line_to(x0, y + 46)
            cr.set_source_rgba(*pal["line"])
            cr.set_line_width(0.6)
            cr.stroke()
        text(cr, lab.upper(), x0, y + 9, 9.5, pal["sub"], Pango.Weight.BOLD, width=cw, align="center", spacing=0.5)
        text(cr, val, x0, y + 25, 17 if len(val) < 8 else 14.5, pal["text"], Pango.Weight.MEDIUM, width=cw, align="center")
    if comp:
        text(cr, comp, 10 + cw * 2, y + 44, 9.5, pal["sub"], width=cw, align="center")

    # --- pie: última actualización / estado de la conexión
    fy = BASE_H - 26
    ago = weather.age_text(data["fetched_at"], st.now)
    if st.error:
        cr.arc(PAD + 4, fy + 8, 3.2, 0, 2 * math.pi)
        cr.set_source_rgba(1.0, 0.72, 0.2, 1)
        cr.fill()
        text(cr, "Sin conexión · datos de %s" % ago, PAD + 14, fy, 10.5, pal["sub"], width=W - PAD * 2 - 14)
    else:
        text(cr, ("Actualizando…" if st.loading else "Actualizado %s" % ago), PAD, fy, 10.5, pal["sub"], width=W - PAD * 2)


def _temp_color(c):
    """Color de la barra de rango: azul (frío) -> verde -> amarillo -> naranja (calor)."""
    stops = ((-5, (0.35, 0.60, 1.0)), (8, (0.35, 0.78, 0.95)), (17, (0.45, 0.88, 0.60)),
             (24, (1.0, 0.85, 0.30)), (32, (1.0, 0.62, 0.22)), (40, (1.0, 0.36, 0.25)))
    if c <= stops[0][0]:
        return stops[0][1]
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if c <= t1:
            k = (c - t0) / (t1 - t0)
            return tuple(a + (b - a) * k for a, b in zip(c0, c1))
    return stops[-1][1]


def _placeholder(cr, st, pal):
    cfg = st.cfg
    text(cr, cfg["city"], PAD, 15, 18, pal["text"], Pango.Weight.SEMIBOLD, width=BASE_W - PAD * 2)
    if st.error:
        msg, sub = "Sin datos del clima", "No hay conexión y aún no hay datos guardados.\nSe reintentará automáticamente."
    else:
        msg, sub = "Cargando el clima…", "Obteniendo datos de Open-Meteo"
    icons.draw(cr, "cloud", BASE_W / 2 - 50, 150, 100, True)
    text(cr, msg, 0, 270, 17, pal["text"], Pango.Weight.SEMIBOLD, width=BASE_W, align="center")
    text(cr, sub, 20, 298, 12, pal["sub"], width=BASE_W - 40, align="center")
