"""
Maak de afbeeldingen voor de Help (hud/help_img/<taal>/<naam>.jpg): echte schermen
met live gegevens en genummerde markeringen op de onderdelen uit hud/help6.FIGURES.

    py -3.14 make_help_images.py            # Engels en Nederlands
    py -3.14 make_help_images.py nl         # één taal

Draai dit opnieuw als het uiterlijk verandert (bij een release). Het gebruikt een
tijdelijke map als HAMIOS6_HOME: de echte instellingen blijven buiten schot.
Netwerk nodig (DX-spots, NOAA, ionosondes) — ongeveer een minuut per taal.
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT_W = 1400                        # breedte van de opgeslagen afbeelding (px)
WIN = (1600, 1000)                  # venstergrootte bij het maken


def _targets(w):
    """sleutel → (onderdeel, plek van de markering) per afbeelding."""
    v = w.views
    tb, wc = w.topbar, w.winctl
    mp = v["map"]
    lay = mp.layers
    dock = w.dock

    def panel_btns():
        return dock.panel_area
    return {
        "window": {
            "verdict": (tb.chip, "below"), "search": (tb.search, "below"), "bell": (tb.bell, "below"),
            "clock": (tb.clock, "below"), "catbar": (w.catbar, "below"), "help": (wc.help_btn, "below"),
            "gear": (wc.gear, "below"), "full": (wc.full, "below"), "exit": (wc.exit_btn, "below"),
            "dock": (dock, "above-left"), "overview": (dock.overview, "above"),
            "viewbtns": (panel_btns(), "above"),
        },
        "map": {
            "brief": (mp.brief, "tr"), "space": (mp.space, "tr"), "lightning": (mp.lightning, "tr"),
            "nextpass": (mp.nextpass, "tr"), "side": (mp.side, "tl"), "map": (w.map, "map"),
        },
        "layers": {
            "style": (lay.style_group.buttons()[0], "left"), "overlays": (next(iter(lay.checks.values())), "left"),
            "propmap": (lay.prop, "left"), "panels": (next(iter(lay.panel_checks.values())), "left"),
        },
        "bands": {
            "radar": (v["bands"].radar_panel, "tr"), "list": (v["bands"].list_panel, "tr"),
            "viewbtns": (panel_btns(), "above"),
        },
        "console": {
            "rig": (v["console"].rig, "tr"), "work": (v["console"].work, "tr"),
            "beam": (v["console"].beam, "tr"), "station": (v["console"].station, "tr"),
            "viewbtns": (panel_btns(), "above"),
        },
        "sats": {
            "map": (w.map, "map-sats"), "passes": (v["sats"].passes, "tr"), "doppler": (v["sats"].doppler, "tr"),
            "viewbtns": (panel_btns(), "above"),
        },
        "antennas": {"left": (v["antennas"].left, "tr"), "scene": (v["antennas"].scene, "tr"),
                     "result": (v["antennas"].result, "tr"), "viewbtns": (panel_btns(), "above")},
        "listen": {"lists": (v["listen"].panel, "tr"), "selected": (v["listen"].side, "tr")},
        "space": {
            "solar": (v["space"].solar, "tr"), "now": (v["space"].now, "tr"),
            "overview": (v["space"].overview, "tr"), "storm": (v["space"].storm, "tr"),
            "charts": (v["space"].charts, "tr"), "meteor": (v["space"].meteor, "tr"),
            "iono": (v["space"].iono, "tr"), "sun": (v["space"].sun, "tr"),
        },
    }


VIEW_OF = {"window": "map", "map": "map", "layers": "map", "bands": "bands", "console": "console",
           "sats": "sats", "listen": "listen", "space": "space", "antennas": "antennas"}


def _marker_pos(w, widget, where):
    from PySide6.QtCore import QPoint
    if where == "map":
        return QPoint(int(w.width() * 0.58), int(w.height() * 0.80))
    if where == "map-sats":
        return QPoint(int(w.width() * 0.50), int(w.height() * 0.22))
    tl = widget.mapTo(w, QPoint(0, 0))
    ww, hh = widget.width(), widget.height()
    x, y = tl.x(), tl.y()
    return {
        # panelen: op de linkerbovenhoek, half erbuiten (daar staat nooit inhoud)
        "tr": QPoint(x + 2, y + 2), "tl": QPoint(x + 2, y + 2),
        "below": QPoint(x + ww // 2, y + hh + 16), "above": QPoint(x + ww // 2, y - 16),
        "above-left": QPoint(x + 26, y - 16), "left": QPoint(x - 24, y + hh // 2),
    }[where]


def _draw_markers(img, points):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QPainter, QPen
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    f = QFont("Segoe UI", 12)
    f.setBold(True)
    p.setFont(f)
    r = 15
    for n, pt in enumerate(points, 1):
        rect = QRectF(pt.x() - r, pt.y() - r, 2 * r, 2 * r)
        p.setPen(QPen(QColor(0, 0, 0, 150), 5))
        p.drawEllipse(rect)
        p.setPen(QPen(QColor("#1a0f00"), 2))
        p.setBrush(QColor("#ff9a1f"))
        p.drawEllipse(rect)
        p.setPen(QColor("#1a0f00"))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(n))
    p.end()


def run_language(lang: str) -> int:
    home = tempfile.mkdtemp(prefix=f"h6help_{lang}_")
    os.environ["HAMIOS6_HOME"] = home
    os.environ["HAMIOS_UPDATE_CHECK"] = "0"
    try:
        for f in ("worldmap_eq.jpg", "worldmap_eq_hires.jpg"):
            if os.path.exists(os.path.join(ROOT, f)):
                shutil.copy2(os.path.join(ROOT, f), home)
        os.makedirs(os.path.join(home, "config"))
        for f in (glob.glob(os.path.join(ROOT, "config", "hamios_tle*.json"))
                  + glob.glob(os.path.join(ROOT, "config", "cty.dat"))
                  + glob.glob(os.path.join(ROOT, "config", "hamios_eibi*"))
                  + glob.glob(os.path.join(ROOT, "config", "hamios_tz_cache.json"))):
            shutil.copy2(f, os.path.join(home, "config"))
        sys.path.insert(0, ROOT)
        from PySide6.QtCore import QEventLoop, QTimer, Qt
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QApplication
        app = QApplication([])
        from hud.style import apply_app_font
        apply_app_font(app)
        from hud.checks import CHECK_QSS
        app.setStyleSheet(CHECK_QSS)
        from modules.config import AppConfig
        from modules.i18n import set_language
        cfg = AppConfig()
        cfg.language = lang
        set_language(lang)
        cfg.qth_locator = "JO22"
        cfg.sat_selected = ["ISS"]
        cfg.sat_path = ["ISS"]
        cfg.sat_fp = ["ISS"]
        cfg.show_grayline = True
        from hud.cat_controller import CatController
        from hud.core import Core
        from hud.help6 import FIGURES
        from hud.window import HudWindow
        cat = CatController(cfg)
        core = Core(cfg, cat)
        w = HudWindow(cfg, cat=cat, core=core)
        w.resize(*WIN)
        w.show()
        core.start()

        def wait(s):
            loop = QEventLoop()
            QTimer.singleShot(int(s * 1000), loop.quit)
            loop.exec()
        wait(20)
        out_dir = os.path.join(ROOT, "hud", "help_img", lang)
        os.makedirs(out_dir, exist_ok=True)
        for name, _en, _nl, keys in FIGURES:
            w.dock.select(VIEW_OF[name])
            wait(6 if name == "console" else 2.5)
            if name == "console":
                cp = w.views["console"]
                if cp.work.rows and cp.work.rows[0].w:
                    cp._pick(cp.work.rows[0].w)
                    wait(1)
            if name == "antennas":
                ap = w.views["antennas"]
                ap.model.set(kind="inverted_v", band="40m")
                ap.show_tool("design")
                wait(5)
            if name == "listen":
                lp = w.views["listen"]
                ev = lp.eibi
                if ev.model.recs:
                    import hud.eibi_view as EVm
                    ev.table.selectRow(3)
                    lp._picked("eibi", EVm.detail_for(ev.model.recs[3]))
                    wait(0.5)
            if name == "layers":
                w.views["map"].btn_layers.setChecked(True)
                wait(0.8)
            core.alerts.clear()                  # meldingenteller lijkt anders op een nummer
            QApplication.processEvents()
            targets = _targets(w)[name]
            img = w.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
            img.setDevicePixelRatio(1.0)
            sx = img.width() / w.width()
            from PySide6.QtCore import QPoint
            pts = []
            for key, *_ in keys:
                wid, where = targets[key]
                pt = _marker_pos(w, wid, where)
                pts.append(QPoint(int(pt.x() * sx), int(pt.y() * sx)))
            _draw_markers(img, pts)
            if name == "layers":
                w.views["map"].btn_layers.setChecked(False)
            img = img.scaledToWidth(OUT_W, Qt.TransformationMode.SmoothTransformation)
            path = os.path.join(out_dir, f"{name}.jpg")
            img.save(path, "JPG", 86)
            print(f"{lang}/{name}.jpg  {os.path.getsize(path) // 1024} kB", flush=True)
        w.close()
        return 0
    finally:
        shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    langs = sys.argv[1:] or ["en", "nl", "de", "fr"]
    if len(langs) == 1:
        sys.exit(run_language(langs[0]))
    rc = 0
    for lg in langs:                 # elke taal in een eigen proces (teksten staan vast bij het opbouwen)
        rc |= subprocess.call([sys.executable, os.path.abspath(__file__), lg])
    sys.exit(rc)
