#!/bin/sh
# Genera dist/clima-glass_<versión>_all.deb   (no necesita root)
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(python3 -c "import re;print(re.search(r'__version__ = \"(.+?)\"', open('$SRC/clima_glass/__init__.py').read()).group(1))")"
STAGE="$SRC/build/deb"
rm -rf "$STAGE"
install -d "$STAGE/DEBIAN" "$STAGE/usr/bin" "$STAGE/usr/lib/clima-glass" "$STAGE/usr/share/applications" \
           "$STAGE/usr/share/doc/clima-glass" "$STAGE/etc/NetworkManager/dispatcher.d"
cp -r "$SRC/clima_glass" "$STAGE/usr/lib/clima-glass/"
find "$STAGE" -name __pycache__ -type d -prune -exec rm -rf {} +
install -m 755 "$SRC/bin/clima-glass" "$STAGE/usr/bin/clima-glass"
install -m 644 "$SRC/data/clima-glass.desktop" "$STAGE/usr/share/applications/clima-glass.desktop"
for s in 48 64 128 256; do
    install -d "$STAGE/usr/share/icons/hicolor/${s}x${s}/apps"
    install -m 644 "$SRC/data/icons/clima-glass-$s.png" "$STAGE/usr/share/icons/hicolor/${s}x${s}/apps/clima-glass.png"
done
install -m 755 "$SRC/packaging/dispatcher/91-clima-glass-location" "$STAGE/etc/NetworkManager/dispatcher.d/91-clima-glass-location"
install -m 644 "$SRC/README.md" "$SRC/LICENSE" "$STAGE/usr/share/doc/clima-glass/"
find "$STAGE/usr" -type d -exec chmod 755 {} +
find "$STAGE/usr/lib" -type f -exec chmod 644 {} +
SIZE="$(du -sk "$STAGE/usr" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<CTL
Package: clima-glass
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Installed-Size: $SIZE
Depends: python3 (>= 3.9), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-pango-1.0, gir1.2-gdkpixbuf-2.0
Recommends: fonts-lato
Maintainer: Clima Glass <noreply@example.invalid>
Homepage: https://open-meteo.com/
Description: Widget de clima con efecto cristal para escritorios X11
 Un único widget de escritorio con el clima actual, pronóstico por horas y de
 cinco días, con cristal esmerilado que desenfoca de verdad el fondo de
 pantalla. Datos de Open-Meteo, sin clave de API. Pensado para XFCE.
CTL
echo /etc/NetworkManager/dispatcher.d/91-clima-glass-location > "$STAGE/DEBIAN/conffiles"
cat > "$STAGE/DEBIAN/postinst" <<'PST'
#!/bin/sh
set -e
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -f /usr/share/icons/hicolor >/dev/null 2>&1 || true
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
exit 0
PST
cp "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/postrm"
chmod 755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/postrm"
mkdir -p "$SRC/dist"
OUT="$SRC/dist/clima-glass_${VERSION}_all.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$OUT" >/dev/null
echo "Paquete generado: $OUT"
