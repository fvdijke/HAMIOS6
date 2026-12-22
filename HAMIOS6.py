"""
HAMIOS 6 — startpunt.

Draait naast HAMIOS 5: eigen map, eigen config, eigen EXE. De rekenmodules
komen uit v5 (modules/), de nieuwe Focus HUD-interface staat in hud/.

    py -3.14 HAMIOS6.py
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


_BUNDLED = ("worldmap_eq.jpg", "worldmap_eq_hires.jpg", "hamios.ico", "HAMIOS_LOGO.png",
            os.path.join("config", "hamios_resources_defaults.json"),
            os.path.join("config", "hamios_resources.json"))


def seed_bundled_files(app_dir: str = APP_DIR, bundle: str | None = None) -> list[str]:
    """EXE: zet de meegeleverde bestanden één keer naast de EXE (nooit overschrijven).

    De code leest de wereldkaart, het icoon en de resources uit APP_DIR; zonder
    deze stap zou een verse installatie zonder kaart starten tot de download klaar is.
    """
    import shutil
    bundle = bundle or getattr(sys, "_MEIPASS", None)
    if not bundle or os.path.normcase(os.path.abspath(bundle)) == os.path.normcase(os.path.abspath(app_dir)):
        return []
    done = []
    for rel in _BUNDLED:
        src, dst = os.path.join(bundle, rel), os.path.join(app_dir, rel)
        if os.path.exists(dst) or not os.path.exists(src):
            continue
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            done.append(rel)
        except OSError as e:
            print(f"kon {rel} niet klaarzetten: {e}")
    return done


LOG_FILE = os.path.join(APP_DIR, "config", "hamios6.log")
_LOG_MAX = 1_000_000                     # groter: opnieuw beginnen


def setup_log(path: str = LOG_FILE, force: bool = False):
    """Fouten en meldingen naar config/hamios6.log.

    De EXE heeft geen console: zonder dit verdwijnt elke fout (ook in een
    klik-afhandeling) zonder spoor. Als script blijft alles op de console,
    tenzij force.
    """
    import datetime as _dt
    import traceback
    if not force and sys.stderr is not None and not getattr(sys, "frozen", False):
        return None
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        mode = "w" if os.path.exists(path) and os.path.getsize(path) > _LOG_MAX else "a"
        log = open(path, mode, encoding="utf-8", buffering=1)
    except OSError:
        return None
    from modules.version import VERSION_LABEL
    log.write(f"\n=== HAMIOS {VERSION_LABEL} gestart {_dt.datetime.now():%Y-%m-%d %H:%M:%S} ===\n")
    sys.stdout = sys.stderr = log

    def hook(etype, value, tb):
        log.write(f"[{_dt.datetime.now():%H:%M:%S}] FOUT\n")
        log.write("".join(traceback.format_exception(etype, value, tb)))
    sys.excepthook = hook
    return log


def _boot_splash_running() -> bool:
    """Alleen de Windows-EXE heeft het opstartplaatje van de bootloader; PyInstaller zet
    dan _PYI_SPLASH_IPC. Zonder die variabele niet importeren: op macOS/Linux zit
    pyi_splash wel in de build, maar het importeren gaf daar een (onschuldige) traceback."""
    return bool(getattr(sys, "frozen", False)) and "_PYI_SPLASH_IPC" in os.environ


# Eén keer bij het starten vastleggen: pyi_splash haalt _PYI_SPLASH_IPC zelf weg zodra
# het geïmporteerd wordt (in boot_text), en daarna zou close_boot_splash niets meer zien
_BOOT_SPLASH = _boot_splash_running()


def close_boot_splash():
    """EXE: het opstartplaatje van de bootloader (tijdens het uitpakken) sluiten."""
    if not _BOOT_SPLASH:
        return
    try:
        import pyi_splash                    # bestaat alleen in de EXE met Splash
        pyi_splash.close()
    except Exception:
        pass


def boot_text(text: str):
    if not _BOOT_SPLASH:
        return
    try:
        import pyi_splash
        pyi_splash.update_text(text)
    except Exception:
        pass


def offer_v5_import(cfg, parent=None) -> int:
    """Vraag één keer of de v5-instellingen overgenomen moeten worden."""
    if v5_import.already_asked(APP_DIR):
        return 0
    src = v5_import.find_v5_config(APP_DIR)
    if not src:
        v5_import.mark_asked(APP_DIR, None, 0)
        return 0
    close_boot_splash()                     # anders kan het opstartplaatje deze vraag bedekken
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


def prewarm_timezone(cfg) -> None:
    """De QTH-tijdzone alvast in een thread inlezen (tzdata, ~0,2 s de eerste keer).

    ZoneInfo bewaart elke zone; de bovenbalk en Banden vragen hem straks op en
    krijgen hem dan meteen, in plaats van tijdens het opbouwen van het venster."""
    import threading

    def work():
        try:
            import zoneinfo
            from modules.header import tz_name_cached
            name = tz_name_cached(float(cfg.qth_lat), float(cfg.qth_lon))
            if name:
                zoneinfo.ZoneInfo(name)
        except Exception:
            pass
    threading.Thread(target=work, daemon=True, name="tz-prewarm").start()


def main() -> int:
    boot_text("HAMIOS 6 · starting…")
    setup_log()
    seed_bundled_files()
    app = QApplication(sys.argv)
    app.setApplicationName("HAMIOS 6")
    from modules.qthreads import gc_on_gui_thread
    gc_on_gui_thread(app)
    from hud.style import apply_app_font
    apply_app_font(app)
    from hud.checks import CHECK_QSS
    app.setStyleSheet(CHECK_QSS)            # één vinkjesstijl, ook in v5-onderdelen
    from hud.tooltips import install as install_tooltips
    install_tooltips(app)                   # leesbare tooltips overal (vóór alle onderdelen)
    ico = os.path.join(APP_DIR, "hamios.ico")
    if os.path.exists(ico):
        app.setWindowIcon(QIcon(ico))

    cfg = load_config()
    set_language(getattr(cfg, "language", "en"))
    offer_v5_import(cfg)
    prewarm_timezone(cfg)

    from hud.cat_controller import CatController
    from hud.core import Core
    splash = None
    if getattr(cfg, "show_splash", True):
        from hud.splash import SplashScreen
        splash = SplashScreen(cfg)
        from hud.splash import place_like_boot
        place_like_boot(splash)                      # zelfde plek en maat als het uitpak-plaatje
        splash.show()
        splash.repaint()                             # echt getekend vóór het uitpak-plaatje weggaat
        app.processEvents()
        import time
        time.sleep(0.04)                             # één schermverversing: geen zwart tussenbeeld
    close_boot_splash()
    cat = CatController(cfg)
    core = Core(cfg, cat)
    if splash is not None:
        splash.attach(core, cat)
    # Gegevens al ophalen terwijl het venster wordt opgebouwd: de downloads lopen in
    # threads en hun signalen komen pas binnen als de event-loop draait (dan bestaat
    # het venster al), dus geen scherm mist de eerste gegevens.
    core.start()
    cat.start()
    win = HudWindow(cfg, cat=cat, core=core)
    if splash is not None:
        splash.finished.connect(win.showMaximized)
        if splash._closed:                       # al overgeslagen (klik) tijdens het opbouwen
            win.showMaximized()
    else:
        win.showMaximized()
    code = app.exec()
    save_config(cfg)
    return code


def finish(code: int = 0):
    """Na het opslaan direct stoppen, zonder Qt's eigen opruimronde.

    Bij het normaal beëindigen ruimt Python de PySide-objecten op nadat Qt al deels
    is afgebroken; dat gaf geregeld een geheugenfout (access violation) ná het
    afsluiten. Alles is dan al bewaard (closeEvent en main slaan de config op),
    dus netjes wegschrijven en meteen stoppen."""
    for f in (sys.stdout, sys.stderr):
        try:
            if f is not None:
                f.flush()
        except Exception:
            pass
    os._exit(code)


if __name__ == "__main__":
    finish(main())
