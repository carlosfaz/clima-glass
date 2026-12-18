"""Genera los iconos PNG de la aplicación con el mismo dibujo vectorial del widget."""
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import cairo
from clima_glass import icons

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "icons")
for size in (48, 64, 128, 256):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surf)
    m, r = size * 0.04, size * 0.22
    x, y, w = m, m, size - 2 * m
    cr.new_sub_path()
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + w - r, 0), (x + r, y + w - r, 90), (x + r, y + r, 180)):
        cr.arc(cx, cy, r, math.radians(a0), math.radians(a0 + 90))
    cr.close_path()
    g = cairo.LinearGradient(0, 0, size, size)
    g.add_color_stop_rgb(0, 0.30, 0.62, 1.0)
    g.add_color_stop_rgb(1, 0.12, 0.25, 0.62)
    cr.set_source(g)
    cr.fill_preserve()
    g = cairo.LinearGradient(0, 0, 0, size)
    g.add_color_stop_rgba(0, 1, 1, 1, 0.35)
    g.add_color_stop_rgba(0.5, 1, 1, 1, 0.0)
    cr.set_source(g)
    cr.fill_preserve()
    cr.set_source_rgba(1, 1, 1, 0.45)
    cr.set_line_width(max(1, size / 64))
    cr.stroke()
    icons.draw(cr, "partly", size * 0.12, size * 0.12, size * 0.76, True)
    surf.write_to_png(os.path.join(OUT, "clima-glass-%d.png" % size))
