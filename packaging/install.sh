#!/bin/sh
# Instala Clima Glass solo para tu usuario (no necesita sudo salvo para instalar dependencias que falten).
#   ./packaging/install.sh [--autostart] [--no-start]
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
LIB="$HOME/.local/share/clima-glass"
BIN="$HOME/.local/bin"
AUTOSTART=0; START=1
for a in "$@"; do
    case "$a" in
        --autostart) AUTOSTART=1 ;;
        --no-start) START=0 ;;
        *) echo "Opción desconocida: $a"; exit 2 ;;
    esac
done

if ! python3 -c "import gi; gi.require_version('Gtk','3.0'); gi.require_version('Gdk','3.0'); gi.require_version('Pango','1.0'); gi.require_version('PangoCairo','1.0'); gi.require_version('GdkPixbuf','2.0'); from gi.repository import Gtk, Pango, PangoCairo, GdkPixbuf; import cairo" >/dev/null 2>&1; then
    echo "Faltan dependencias de GTK para Python. Se instalarán con apt (puede pedirte la contraseña)..."
    sudo apt-get install -y python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-pango-1.0 gir1.2-gdkpixbuf-2.0
fi

echo "Instalando en $LIB"
mkdir -p "$LIB" "$BIN" "$HOME/.local/share/applications"
rm -rf "$LIB/clima_glass"
cp -r "$SRC/clima_glass" "$LIB/"
find "$LIB" -name __pycache__ -type d -prune -exec rm -rf {} +
cp "$SRC/bin/clima-glass" "$BIN/clima-glass"; chmod +x "$BIN/clima-glass"
for s in 48 64 128 256; do
    d="$HOME/.local/share/icons/hicolor/${s}x${s}/apps"
    mkdir -p "$d"; cp "$SRC/data/icons/clima-glass-$s.png" "$d/clima-glass.png"
done
sed "s|^Exec=clima-glass|Exec=$BIN/clima-glass|" "$SRC/data/clima-glass.desktop" > "$HOME/.local/share/applications/clima-glass.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -f "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true

if [ "$AUTOSTART" = 1 ]; then
    mkdir -p "$HOME/.config/autostart"
    sed "s|^Exec=clima-glass|Exec=$BIN/clima-glass|" "$SRC/data/clima-glass.desktop" > "$HOME/.config/autostart/clima-glass.desktop"
    echo "Inicio automático activado."
fi
case ":$PATH:" in *":$BIN:"*) ;; *) echo "Aviso: $BIN no está en tu PATH; usa el lanzador del menú o la ruta completa." ;; esac
echo "Listo. Aparece en el menú de aplicaciones como «Clima Glass» o ejecuta: clima-glass"
if [ "$START" = 1 ] && [ -n "$DISPLAY" ]; then
    nohup "$BIN/clima-glass" >/dev/null 2>&1 &
fi
