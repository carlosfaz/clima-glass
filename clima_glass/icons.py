"""Iconos meteorológicos dibujados con Cairo (vectoriales, sin imágenes ni recursos de terceros).

Cada icono se dibuja dentro de un cuadrado de lado s con su esquina en (x, y).
"""
import math

import cairo


def _grad(y0, y1, c0, c1, x=0):
    g = cairo.LinearGradient(x, y0, x, y1)
    g.add_color_stop_rgb(0, *c0)
    g.add_color_stop_rgb(1, *c1)
    return g


def _hex(h):
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


SUN_A, SUN_B = _hex("#FFE066"), _hex("#FF9F0A")
MOON_A, MOON_B = _hex("#FFF6D6"), _hex("#D9D2B0")
CLOUD_A, CLOUD_B = _hex("#FFFFFF"), _hex("#C3CEDD")
STORM_A, STORM_B = _hex("#B9C2CF"), _hex("#6E7A8C")
RAIN_A, RAIN_B = _hex("#E4E9F0"), _hex("#9DA9BA")
DROP = _hex("#59C2FF")
BOLT_A, BOLT_B = _hex("#FFF08A"), _hex("#FFB300")


def _sun(cr, cx, cy, r, rays=True):
    if rays:
        cr.save()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(r * 0.2)
        for i in range(8):
            a = i * math.pi / 4
            cr.move_to(cx + math.cos(a) * r * 1.35, cy + math.sin(a) * r * 1.35)
            cr.line_to(cx + math.cos(a) * r * 1.75, cy + math.sin(a) * r * 1.75)
            cr.set_source_rgba(*SUN_A, 0.95)
            cr.stroke()
        cr.restore()
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.set_source(_grad(cy - r, cy + r, SUN_A, SUN_B))
    cr.fill()


def _moon(cr, cx, cy, r):
    cr.save()
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.arc(cx + r * 0.55, cy - r * 0.35, r * 0.88, 0, 2 * math.pi)
    cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    cr.clip()
    cr.set_fill_rule(cairo.FILL_RULE_WINDING)
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.set_source(_grad(cy - r, cy + r, MOON_A, MOON_B))
    cr.fill()
    cr.restore()
    # el clip anterior deja la media luna; unas estrellitas la acompañan
    cr.save()
    cr.set_source_rgba(1, 1, 1, 0.85)
    for dx, dy, k in ((0.95, -0.55, 0.09), (0.6, 0.55, 0.06)):
        cr.arc(cx + dx * r, cy + dy * r, r * k, 0, 2 * math.pi)
        cr.fill()
    cr.restore()


def _cloud(cr, x, y, w, ca=CLOUD_A, cb=CLOUD_B, shadow=True):
    """Nube en una caja de ancho w (alto ~0.62 w) con esquina superior izquierda en (x, y)."""
    def shape():
        cr.new_path()
        cr.arc(x + w * 0.28, y + w * 0.40, w * 0.19, 0, 2 * math.pi)
        cr.new_sub_path()
        cr.arc(x + w * 0.52, y + w * 0.29, w * 0.27, 0, 2 * math.pi)
        cr.new_sub_path()
        cr.arc(x + w * 0.76, y + w * 0.41, w * 0.18, 0, 2 * math.pi)
        # base redondeada
        rx, ry, rw, rh, rr = x + w * 0.09, y + w * 0.40, w * 0.86, w * 0.22, w * 0.11
        cr.new_sub_path()
        cr.arc(rx + rw - rr, ry + rr, rr, -math.pi / 2, 0)
        cr.arc(rx + rw - rr, ry + rh - rr, rr, 0, math.pi / 2)
        cr.arc(rx + rr, ry + rh - rr, rr, math.pi / 2, math.pi)
        cr.arc(rx + rr, ry + rr, rr, math.pi, 1.5 * math.pi)
        cr.close_path()
    if shadow:
        cr.save()
        cr.translate(0, w * 0.035)
        shape()
        cr.set_source_rgba(0, 0, 0, 0.16)
        cr.fill()
        cr.restore()
    shape()
    cr.set_source(_grad(y + w * 0.02, y + w * 0.62, ca, cb))
    cr.fill()


def _drops(cr, x, y, w, n, thick):
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_width(w * thick)
    xs = [0.30, 0.50, 0.70][:n] if n == 3 else [0.38, 0.62]
    for i, fx in enumerate(xs):
        off = (i % 2) * w * 0.06
        cr.move_to(x + w * fx + w * 0.04, y + off)
        cr.line_to(x + w * fx - w * 0.03, y + off + w * 0.16)
        cr.set_source_rgba(*DROP, 1)
        cr.stroke()
    cr.restore()


def _flakes(cr, x, y, w):
    cr.save()
    cr.set_source_rgba(1, 1, 1, 0.97)
    for i, (fx, fy) in enumerate(((0.30, 0.02), (0.52, 0.12), (0.72, 0.02))):
        cr.arc(x + w * fx, y + w * fy, w * 0.045, 0, 2 * math.pi)
        cr.fill()
    cr.restore()


def _bolt(cr, x, y, w):
    cr.save()
    pts = ((0.54, -0.02), (0.40, 0.16), (0.50, 0.16), (0.44, 0.32), (0.64, 0.10), (0.53, 0.10), (0.60, -0.02))
    cr.move_to(x + w * pts[0][0], y + w * pts[0][1])
    for px, py in pts[1:]:
        cr.line_to(x + w * px, y + w * py)
    cr.close_path()
    cr.set_source(_grad(y, y + w * 0.32, BOLT_A, BOLT_B))
    cr.fill()
    cr.restore()


def draw(cr, kind, x, y, s, is_day=True):
    """Dibuja el icono `kind` ('clear', 'partly', 'cloud', 'fog', 'drizzle', 'rain', 'snow', 'thunder')."""
    cr.save()
    cr.translate(x, y)
    if kind == "clear":
        if is_day:
            _sun(cr, s * 0.5, s * 0.5, s * 0.25)
        else:
            _moon(cr, s * 0.48, s * 0.5, s * 0.30)
    elif kind == "partly":
        if is_day:
            _sun(cr, s * 0.38, s * 0.36, s * 0.19)
        else:
            _moon(cr, s * 0.36, s * 0.36, s * 0.21)
        _cloud(cr, s * 0.14, s * 0.32, s * 0.78)
    elif kind == "cloud":
        _cloud(cr, s * 0.05, s * 0.22, s * 0.9)
    elif kind == "fog":
        _cloud(cr, s * 0.13, s * 0.16, s * 0.74, (0.93, 0.95, 0.98), (0.72, 0.77, 0.85))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(s * 0.07)
        for i, (x0, x1) in enumerate(((0.18, 0.82), (0.30, 0.72), (0.22, 0.78))):
            yy = s * (0.68 + i * 0.12)
            cr.move_to(s * x0, yy)
            cr.line_to(s * x1, yy)
            cr.set_source_rgba(1, 1, 1, 0.85)
            cr.stroke()
    elif kind in ("rain", "drizzle"):
        _cloud(cr, s * 0.10, s * 0.10, s * 0.80, RAIN_A, RAIN_B)
        _drops(cr, s * 0.10, s * 0.62, s * 0.80, 3 if kind == "rain" else 2, 0.055 if kind == "rain" else 0.04)
    elif kind == "snow":
        _cloud(cr, s * 0.10, s * 0.10, s * 0.80, RAIN_A, RAIN_B)
        _flakes(cr, s * 0.10, s * 0.74, s * 0.80)
    elif kind == "thunder":
        _cloud(cr, s * 0.10, s * 0.08, s * 0.80, STORM_A, STORM_B)
        _bolt(cr, s * 0.10, s * 0.62, s * 0.80)
    else:
        _cloud(cr, s * 0.05, s * 0.22, s * 0.9)
    cr.restore()
