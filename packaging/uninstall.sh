#!/bin/sh
# Desinstala Clima Glass de tu usuario.  ./packaging/uninstall.sh [--purge]
#   --purge  borra también tu configuración (~/.config/clima-glass) y la caché (~/.cache/clima-glass)
pkill -f "^python3 -m clima_glass" 2>/dev/null || true
rm -rf "$HOME/.local/share/clima-glass"
rm -f "$HOME/.local/bin/clima-glass" \
      "$HOME/.local/share/applications/clima-glass.desktop" \
      "$HOME/.config/autostart/clima-glass.desktop"
for s in 48 64 128 256; do rm -f "$HOME/.local/share/icons/hicolor/${s}x${s}/apps/clima-glass.png"; done
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -f "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
if [ "$1" = "--purge" ]; then
    rm -rf "$HOME/.config/clima-glass" "$HOME/.cache/clima-glass"
    echo "Configuración y caché eliminadas."
fi
echo "Clima Glass desinstalado."
