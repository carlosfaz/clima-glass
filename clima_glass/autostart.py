"""Inicio automático al iniciar sesión: un .desktop en ~/.config/autostart (estándar XDG, lo respeta XFCE)."""
import os
import shutil

PATH = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart", "clima-glass.desktop")


def _exec():
    return shutil.which("clima-glass") or os.path.expanduser("~/.local/bin/clima-glass")


def enabled():
    return os.path.exists(PATH)


def set_enabled(on):
    if not on:
        try:
            os.remove(PATH)
        except FileNotFoundError:
            pass
        return
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w", encoding="utf-8") as f:
        f.write("[Desktop Entry]\nType=Application\nName=Clima Glass\nComment=Widget de clima con efecto cristal\n"
                "Exec=%s\nIcon=clima-glass\nTerminal=false\nX-GNOME-Autostart-enabled=true\n"
                "X-XFCE-Autostart-Override=true\n" % _exec())
