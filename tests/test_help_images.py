"""Geïllustreerde help: tekst (hud/help6.FIGURES), afbeeldingen en markeringen horen bij elkaar."""

import os
import sys
import unittest

_KEEP: list = []          # Cores leven door tot het einde (zoals in het programma)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


class HelpFigureTests(unittest.TestCase):

    def test_images_exist_for_both_languages(self):
        from hud.help6 import FIGURES, help_img_dir
        for lang in ("en", "nl", "de", "fr"):
            for name, *_ in FIGURES:
                self.assertTrue(os.path.exists(os.path.join(help_img_dir(), lang, f"{name}.jpg")),
                                f"{lang}/{name}.jpg ontbreekt: draai make_help_images.py")

    def test_topics_show_images_with_numbered_text(self):
        from hud.help6 import FIGURES, topics
        for lang in ("en", "nl"):
            html = "".join(h for _c, _t, h in topics(lang))
            for name, _en, _nl, keys in FIGURES:
                self.assertIn(f"src='{lang}/{name}.jpg'", html)
            fig_titles = {(fnl if lang == "nl" else fen) for _n, fen, fnl, _k in FIGURES}
            self.assertTrue(fig_titles <= {t for _c, t, _h in topics(lang)})   # elk plaatje heeft een onderwerp

    def test_german_and_french_figures(self):
        from hud.help6 import FIGURES, topics
        from hud import help_de, help_fr
        for lang, mod in (("de", help_de), ("fr", help_fr)):
            html = "".join(h for _c, _t, h in topics(lang))
            for name, _en, _nl, keys in FIGURES:
                self.assertIn(f"src='{lang}/{name}.jpg'", html)
                self.assertEqual(len(mod.CAPTIONS[name]), len(keys), f"{lang}: {name}")
                for cap in mod.CAPTIONS[name]:
                    self.assertIn(cap.replace("&", "&amp;") if "&" in cap else cap, html)

    def test_every_marker_has_a_widget(self):
        if not os.environ.get("HAMIOS6_HOME"):
            self.skipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from unittest import mock
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication, QWidget
        app = QApplication.instance() or QApplication([])
        with mock.patch("hud.core.NoaaDataManager.refresh"), mock.patch("hud.core.save_config"), \
                mock.patch("modules.config.save_config"):
            from modules.config import AppConfig
            from hud.cat_controller import CatController
            from hud.core import Core
            from hud.help6 import FIGURES
            from hud.window import HudWindow
            import make_help_images as M
            cfg = AppConfig()
            cat = CatController(cfg)
            core = Core(cfg, cat)
            _KEEP.append(core)         # niet opruimen tijdens de testrun (threads/timers)
            w = HudWindow(cfg, cat=cat, core=core)
            w.resize(1600, 1000)
            w.show()
            try:
                for v in ("bands", "console", "sats", "listen", "space", "antennas", "map"):
                    w.dock.select(v)                         # alle schermen opgebouwd
                app.processEvents()
                targets = M._targets(w)
                for name, _en, _nl, keys in FIGURES:
                    self.assertIn(name, M.VIEW_OF)
                    for key, *_ in keys:
                        wid, where = targets[name][key]
                        self.assertIsInstance(wid, QWidget, f"{name}/{key}")
                        M._marker_pos(w, wid, where)          # geen fout
            finally:
                w.close()
                w.deleteLater()
                app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_tune_button_fits_dutch_text(self):
        if not os.environ.get("HAMIOS6_HOME"):
            self.skipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from PySide6.QtGui import QFontMetrics
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from modules.i18n import set_language
        set_language("nl")
        try:
            from hud.map_page import RecRow
            r = RecRow()
            fm = QFontMetrics(r.tune.font())
            self.assertGreaterEqual(r.tune.width(), fm.horizontalAdvance(r.tune.text()) + 12)
        finally:
            set_language("en")


if __name__ == "__main__":
    unittest.main()
