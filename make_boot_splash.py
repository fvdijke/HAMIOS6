"""
Maak splash_boot.png (het uitpak-plaatje van de bootloader) van het echte
HAMIOS-opstartscherm, zodat beide bij de wissel exact samenvallen en het plaatje
altijd de juiste versie toont. Wordt door HAMIOS6.spec bij elke build aangeroepen.

    py -3.10 make_boot_splash.py [uitvoer.png]
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))


def main(out: str) -> int:
    # gewoon Windows-platform (offscreen heeft geen lettertypes); het venster wordt
    # niet getoond, render_boot_image tekent rechtstreeks in een 900x560-afbeelding
    os.environ["HAMIOS_UPDATE_CHECK"] = "0"
    home = tempfile.mkdtemp(prefix="h6boot_")             # geen echte config gebruiken
    os.environ["HAMIOS6_HOME"] = home
    try:
        shutil.copy2(os.path.join(ROOT, "worldmap_eq.jpg"), home)
        sys.path.insert(0, ROOT)
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from hud.style import apply_app_font
        apply_app_font(app)
        from modules.config import AppConfig
        from modules.i18n import set_language
        set_language("en")
        from hud.splash import SplashScreen, render_boot_image
        s = SplashScreen(AppConfig())
        render_boot_image(s, out)
        s._closed = True
        s.hide()
        print(f"splash_boot.png gemaakt: {out}")
        return 0
    finally:
        shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "splash_boot.png")))
