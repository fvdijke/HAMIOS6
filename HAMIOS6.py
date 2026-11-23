"""
HAMIOS 6 (bèta) — startpunt.

Draait naast HAMIOS 5: eigen map, eigen config, eigen EXE. De rekenmodules
komen uit v5 (modules/), de nieuwe Focus HUD-interface staat in hud/.

    py -3.10 HAMIOS6.py
"""

from __future__ import annotations

import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from modules._appdir import APP_DIR
from modules.config import load_config, save_config
from modules.i18n import set_language

from hud import v5_import
from hud.strings import t
from hud.window import HudWindow


def offer_v5_import(cfg, parent=None) -> int:
    """Vraag één keer of de v5-instellingen overgenomen moeten worden."""
    if v5_import.already_asked(APP_DIR):
        return 0
    src = v5_import.find_v5_config(APP_DIR)
    if not src:
        v5_import.mark_asked(APP_DIR, None, 0)
        return 0
    ans = QMessageBox.question(parent, t("import.title"), t("import.text", path=src),
                               QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                               QMessageBox.StandardButton.Yes)
    n = 0
    if ans == QMessageBox.StandardButton.Yes:
        try:
            n = v5_import.import_settings(src, cfg)
            save_config(cfg)
            set_language(getattr(cfg, "language", "en"))
        except Exception as e:  # kapotte v5-config: gewoon verder met standaarden
            print(f"v5-import mislukt: {e}")
            n = 0
    v5_import.mark_asked(APP_DIR, src, n)
    return n


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("HAMIOS 6")
    from hud.style import apply_app_font
    apply_app_font(app)
    ico = os.path.join(APP_DIR, "hamios.ico")
    if os.path.exists(ico):
        app.setWindowIcon(QIcon(ico))

    cfg = load_config()
    set_language(getattr(cfg, "language", "en"))
    offer_v5_import(cfg)

    from hud.cat_controller import CatController
    from hud.core import Core
    splash = None
    if getattr(cfg, "show_splash", True):
        from hud.splash import SplashScreen
        splash = SplashScreen(cfg)
        splash.show()
        app.processEvents()
    cat = CatController(cfg)
    core = Core(cfg, cat)
    win = HudWindow(cfg, cat=cat, core=core)
    if splash is not None:
        splash.attach(core, cat)
        splash.finished.connect(win.showMaximized)
    else:
        win.showMaximized()
    core.start()
    cat.start()
    code = app.exec()
    save_config(cfg)
    return code


if __name__ == "__main__":
    sys.exit(main())
