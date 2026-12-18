# Clima Glass

Un único widget de clima para el escritorio, con cristal esmerilado que desenfoca de verdad tu fondo de pantalla.
Hecho para **Debian 12 + XFCE (X11)**. Datos de [Open-Meteo](https://open-meteo.com/) (sin clave de API).

Muestra: ciudad, temperatura actual grande, condición, máxima/mínima, sensación térmica, humedad, viento,
las próximas 6 horas y los próximos 5 días, con iconos dibujados por el propio programa.

## Instalación

Dependencias (en Debian 12 normalmente ya están todas): `python3`, `python3-gi`, `python3-gi-cairo`,
`gir1.2-gtk-3.0`, `gir1.2-pango-1.0`, `gir1.2-gdkpixbuf-2.0`. Opcional: `fonts-lato` (la tipografía que mejor queda).

**Solo para tu usuario** (no necesita root; pide `sudo` únicamente si falta alguna dependencia):

```bash
./packaging/install.sh --autostart
```

`--autostart` lo arranca solo al iniciar sesión (también se puede activar después en Ajustes). `--no-start` no lo lanza al terminar.

**Con paquete .deb** (para todo el sistema):

```bash
./packaging/build-deb.sh
sudo apt install ./dist/clima-glass_1.0.0_all.deb
```

**Sin instalar**, directo desde el repositorio: `./bin/clima-glass`

## Desinstalación

```bash
./packaging/uninstall.sh            # quita el programa y el inicio automático
./packaging/uninstall.sh --purge    # además borra tu configuración y la caché
sudo apt remove clima-glass         # si lo instalaste con el .deb
```

## Uso

- **Arrastrar** con el botón izquierdo: lo mueves donde quieras; la posición se recuerda.
- **Doble clic**: actualiza ahora.
- **Clic derecho**: Actualizar ahora · Cambiar °C/°F · Ajustes · Salir.
- Ejecutar `clima-glass --settings` (o simplemente lanzarlo otra vez) abre los ajustes de la instancia que ya corre.

## Personalización (Ajustes)

| Ajuste | Qué hace |
|---|---|
| Ciudad | Búsqueda por nombre (Open-Meteo Geocoding) |
| Coordenadas | Latitud/longitud manuales |
| Unidades | °C y km/h, o °F y mph (cambio instantáneo, no descarga nada) |
| Actualizar cada | 15 min, 30 min, 1 h, 2 h, 4 h |
| Modo | Automático (claro u oscuro según lo claro que sea el fondo detrás del cristal), Oscuro, Claro |
| Opacidad del cristal | 0 = casi transparente, 100 = casi opaco |
| Desenfoque | 0-100 |
| Tamaño | 60 %-160 % |
| Tinte según el clima | Color sutil del cielo (soleado, lluvia, noche…) |
| Iniciar con la sesión | Crea/borra `~/.config/autostart/clima-glass.desktop` |

Todo se guarda en `~/.config/clima-glass/config.json` (puedes editarlo a mano con el programa cerrado).
La caché del clima está en `~/.cache/clima-glass/weather.json`.

## Ubicación automática al conectarte (NetworkManager)

Para que el widget siga tu ubicación cuando cambias de red (casa, trabajo, viaje):

```bash
sudo ./packaging/install-dispatcher.sh        # instala /etc/NetworkManager/dispatcher.d/91-clima-glass-location
```

y activa **Ubicación automática** en los Ajustes del widget. (El `.deb` ya incluye el dispatcher; solo falta activar el ajuste.)
Cada vez que NetworkManager reporta `up`, el dispatcher ejecuta `clima-glass --locate` como tu usuario, que consulta tu IP
(`ipapi.co`, con `ipwho.is` de respaldo; el mismo tipo de consulta que hace un `90-auto-timezone`), reintenta hasta 6 veces
mientras la red se estabiliza, y si estás a más de 8 km de la ciudad configurada la cambia, guarda la zona horaria detectada
y el widget se actualiza al instante, esté o no abierto. Elegir una ciudad a mano en los Ajustes desactiva la ubicación automática.
También se consulta una vez 20 s después de arrancar el widget. Quitarlo: `sudo ./packaging/install-dispatcher.sh --remove`.
La geolocalización por IP es aproximada (a veces devuelve la ciudad del proveedor de internet) y con VPN verá la del VPN.

## Actualizar el programa

Con el repositorio: `git pull` y vuelve a ejecutar `./packaging/install.sh` (conserva tu configuración).
Con el .deb: genera el nuevo con `build-deb.sh` e instálalo con `sudo apt install ./dist/…deb`.

## Cómo funciona

**Tecnología elegida: Python 3 + GTK 3 + Cairo.** Ya vienen en Debian/XFCE, así que no añade dependencias
(~60 MB de RAM y ~0,1 % de CPU en reposo, medidos en un portátil con Intel de 3.ª generación).
Alternativas descartadas: Electron (cientos de MB y no resuelve el desenfoque), WebKitGTK (`backdrop-filter` solo
desenfoca dentro de la página, no el escritorio) y Qt (no viene instalado en XFCE).

**El desenfoque.** xfwm4 no desenfoca lo que hay detrás de las ventanas. Siguiendo la idea que usa GlassDesk para Linux
(MIT), el programa hace el desenfoque por su cuenta: lee los píxeles de la *ventana de escritorio* que pinta el fondo
(xfdesktop, o un fondo animado: se localiza por el tipo de ventana `_NET_WM_WINDOW_TYPE_DESKTOP`) justo debajo del
widget, los reduce, desenfoca y satura, y los usa como base del cristal. Como se lee la ventana de escritorio y no la
pantalla, las demás aplicaciones nunca se cuelan en el cristal. El fondo queda fijo al escritorio, así que al arrastrar el
widget cambia lo que se ve a través, como un cristal real. Cuando el fondo cambia hay un fundido de 450 ms.
Sobre eso se pintan: tinte (opacidad), tinte del cielo, brillo superior, borde de luz y sombra.

**El comportamiento de escritorio.** Ventana sin bordes y transparente (visual RGBA + el compositor de xfwm4),
`keep_below` + sin barra de tareas ni paginador: queda por encima del fondo y por debajo del resto de ventanas.
Como una ventana normal, vive en un solo área de trabajo (no te sigue al cambiar de escritorio).

**Datos.** `weather.py` descarga en un hilo (la interfaz no se bloquea), guarda caché y reintenta con espera
creciente (30 s, 1 min, 2 min… máx. 10 min) si no hay conexión; mientras tanto sigue mostrando los últimos datos con
un aviso «Sin conexión · datos de hace X».

```
clima_glass/
  app.py         instancia única (Gtk.Application), menú contextual
  widget.py      ventana: hints de escritorio, arrastre, temporizadores, hilo de red, fundidos
  render.py      todo el dibujo (sin ventana: se puede volcar a PNG y probar)
  backdrop.py    captura de la ventana de escritorio + desenfoque
  icons.py       iconos meteorológicos vectoriales
  weather.py     Open-Meteo, geocodificación, caché, conversiones
  config.py      JSON con validación
  settings_ui.py ventana de ajustes
  autostart.py   inicio automático
  locate.py      ubicación por IP (`clima-glass --locate`, sin GTK)
tests/           pruebas (python3 -m unittest discover -s tests)
packaging/       install.sh, uninstall.sh, build-deb.sh, install-dispatcher.sh, dispatcher/
```

## Limitaciones conocidas

- Solo X11. En Wayland no se puede leer el fondo ni fijar la ventana bajo las demás; no está soportado.
- El desenfoque lo hace el programa, no el compositor (xfwm4 no ofrece desenfoque).
- Si no hay una ventana de escritorio legible, el cristal usa un degradado en lugar del fondo.
- Interfaz solo en español.

## Créditos y licencia

MIT (ver `LICENSE`). Inspirado en la técnica de [GlassDesk](https://github.com/Stapc-svg/GlassDesk) (MIT, © Stapc-svg);
no se copió código ni recursos de ese proyecto. Datos meteorológicos: [Open-Meteo.com](https://open-meteo.com/)
(CC BY 4.0; uso gratuito no comercial). Los iconos y el estilo son dibujos propios inspirados en el widget del clima de macOS;
no incluye recursos de Apple.
