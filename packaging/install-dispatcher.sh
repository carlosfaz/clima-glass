#!/bin/sh
# Instala (o con --remove, quita) el dispatcher de NetworkManager. Necesita root:
#   sudo ./packaging/install-dispatcher.sh [--remove]
set -e
DEST=/etc/NetworkManager/dispatcher.d/91-clima-glass-location
[ "$(id -u)" = 0 ] || { echo "Ejecuta con sudo."; exit 1; }
if [ "$1" = "--remove" ]; then rm -f "$DEST"; echo "Dispatcher eliminado."; exit 0; fi
install -o root -g root -m 755 "$(dirname "$0")/dispatcher/91-clima-glass-location" "$DEST"
echo "Instalado: $DEST"
echo "Activa «Ubicación automática» en los Ajustes de Clima Glass para que tenga efecto."
