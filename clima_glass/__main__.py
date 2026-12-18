import sys

if "--locate" in sys.argv:            # sin GTK: sirve desde el dispatcher de NetworkManager, sin pantalla
    from .locate import cli
    sys.exit(cli())

from .app import run

sys.exit(run())
