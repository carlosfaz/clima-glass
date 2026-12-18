"""Fondo desenfocado del cristal.

xfwm4 (el gestor de ventanas de XFCE) no sabe desenfocar lo que hay detrás de una ventana, así que
el desenfoque lo hacemos nosotros: leemos los píxeles de la ventana de escritorio (la que pinta el
fondo de pantalla, sea xfdesktop o un fondo animado) justo debajo del widget, los desenfocamos y los
usamos como fondo del cristal. Como leemos la ventana de escritorio y no la pantalla, las ventanas de
otras aplicaciones nunca se cuelan en el cristal, y funciona también con fondos que cambian.

Todo el cálculo pesado se hace sobre una versión muy reducida de la imagen, así cuesta milisegundos
incluso sin numpy ni GPU.
"""
import cairo
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf

MARGIN = 48          # px extra alrededor del widget, para poder arrastrarlo sin recapturar a cada píxel


# ------------------------------------------------------------------ matemática del desenfoque (pura)
def _box_line(a, r):
    """Media móvil de radio r con los bordes repetidos."""
    n = len(a)
    pad = [a[0]] * r + a + [a[-1]] * r
    w = 2 * r + 1
    s = sum(pad[:w])
    out = [0.0] * n
    for i in range(n):
        out[i] = s / w
        if i + w < len(pad):
            s += pad[i + w] - pad[i]
    return out


def blur_channels(chans, w, h, sigma):
    """Desenfoque aproximadamente gaussiano (3 pasadas de caja) sobre canales planos. Devuelve la lista de canales."""
    r = max(1, int(sigma * 0.95 + 0.5))
    for ci, ch in enumerate(chans):
        for _ in range(3):
            rows = [_box_line(ch[y * w:(y + 1) * w], r) for y in range(h)]
            cols = [_box_line([rows[y][x] for y in range(h)], r) for x in range(w)]
            ch = [cols[x][y] for y in range(h) for x in range(w)]
        chans[ci] = ch
    return chans


def blur_rgb(pixels, w, h, sigma, rowstride, nchan, saturation=1.0, brightness=1.0):
    """pixels: bytes RGB(A) de un pixbuf. Devuelve (bytearray BGRX para cairo, luminancia media 0..1)."""
    chans = [[0.0] * (w * h) for _ in range(3)]
    for y in range(h):
        base = y * rowstride
        for x in range(w):
            o = base + x * nchan
            i = y * w + x
            chans[0][i], chans[1][i], chans[2][i] = pixels[o], pixels[o + 1], pixels[o + 2]
    blur_channels(chans, w, h, sigma)
    R, G, B = chans
    out = bytearray(w * h * 4)
    lum_sum = 0.0
    for i in range(w * h):
        r, g, b = R[i], G[i], B[i]
        lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
        if saturation != 1.0:            # empuja cada canal lejos del gris, como el "vibrancy" de macOS
            r, g, b = (lum + (c - lum) * saturation for c in (r, g, b))
        r, g, b = (max(0, min(255, int(c * brightness))) for c in (r, g, b))
        o = i * 4
        out[o], out[o + 1], out[o + 2], out[o + 3] = b, g, r, 255
        lum_sum += lum
    return out, lum_sum / (w * h * 255.0)


# ------------------------------------------------------------------ captura
def find_wallpaper_window(screen=None):
    """La ventana de escritorio visible más alta (la que de verdad se ve como fondo), o None."""
    screen = screen or Gdk.Screen.get_default()
    found = None
    for w in screen.get_window_stack() or []:         # orden: de abajo hacia arriba
        try:
            if w.get_type_hint() == Gdk.WindowTypeHint.DESKTOP and w.is_viewable():
                found = w
        except Exception:
            continue
    return found


class Blurred:
    """Resultado de una captura: una imagen pequeña y desenfocada + dónde va en pantalla."""
    def __init__(self, surface, data, ox, oy, scale, luminance, key):
        self.surface = surface        # cairo.ImageSurface pequeña
        self._data = data             # cairo no copia los píxeles: hay que mantenerlos vivos
        self.ox, self.oy = ox, oy     # esquina superior izquierda en coordenadas de pantalla
        self.scale = scale            # píxeles reales por píxel de la imagen pequeña
        self.luminance = luminance    # 0 (negro) .. 1 (blanco)
        self.key = key                # huella: si no cambia, no hace falta repintar


def sigma_for(blur):
    """Intensidad 0-100 -> sigma en píxeles reales (8..44)."""
    return 8 + 0.36 * max(0, min(100, blur))


def capture(rx, ry, w, h, blur, last_key=None, desktop=None):
    """Captura y desenfoca la zona (rx, ry, w, h) en coordenadas de pantalla.

    Devuelve Blurred, o None si no se puede leer el fondo (Wayland, sin ventana de escritorio...).
    Si la imagen reducida es idéntica a la de la captura anterior (last_key) devuelve None también:
    quien llama conserva lo que ya tenía.
    """
    win = desktop or find_wallpaper_window()
    if win is None:
        return None
    try:
        wx, wy, ww, wh = win.get_geometry()
    except Exception:
        return None
    # región ampliada y recortada a lo que la ventana de escritorio realmente tiene
    x0, y0 = max(rx - MARGIN, wx), max(ry - MARGIN, wy)
    x1, y1 = min(rx + w + MARGIN, wx + ww), min(ry + h + MARGIN, wy + wh)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    try:
        pb = Gdk.pixbuf_get_from_window(win, x0 - wx, y0 - wy, x1 - x0, y1 - y0)
    except Exception:
        pb = None
    if pb is None:
        return None
    return from_pixbuf(pb, x0, y0, blur, last_key)


def from_pixbuf(pb, ox, oy, blur, last_key=None):
    """Desenfoca un pixbuf cuya esquina está en (ox, oy) de la pantalla."""
    sigma = sigma_for(blur)
    f = max(6, int(sigma / 3))                     # factor de reducción: cuadrícula chica = cálculo barato
    sw, sh = max(2, pb.get_width() // f), max(2, pb.get_height() // f)
    small = pb.scale_simple(sw, sh, GdkPixbuf.InterpType.HYPER)     # HYPER promedia: no hay aliasing
    pixels = small.get_pixels()
    key = (hash(pixels), blur, sw, sh, ox, oy)
    if key == last_key:
        return None
    data, lum = blur_rgb(pixels, sw, sh, sigma / f, small.get_rowstride(), small.get_n_channels(),
                         saturation=1.35, brightness=1.0)
    surf = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_RGB24, sw, sh, sw * 4)
    return Blurred(surf, data, ox, oy, pb.get_width() / sw, lum, key)
