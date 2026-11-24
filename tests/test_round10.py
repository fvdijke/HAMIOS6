"""Ronde 10: taalwissel (vraag als HUD-sheet ná Instellingen, geen los venster)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class LanguageSwitchTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from unittest import mock
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls._patches = [mock.patch("hud.core.NoaaDataManager.refresh"),
                        mock.patch("modules.config.save_config"),
                        mock.patch("hud.core.save_config"),
                        mock.patch("hud.settings_page.save_config"),
                        mock.patch("PySide6.QtWidgets.QMessageBox.question",
                                   side_effect=AssertionError("geen los Windows-venster"))]
        for p in cls._patches:
            p.start()
        from modules.config import AppConfig
        from hud.cat_controller import CatController
        from hud.core import Core
        from hud.window import HudWindow
        cls.cfg = AppConfig()
        cls.cfg.language = "en"
        cls.cat = CatController(cls.cfg)
        cls.core = Core(cls.cfg, cls.cat)
        cls.win = HudWindow(cls.cfg, cat=cls.cat, core=cls.core)
        cls.win.resize(1400, 900)
        cls.win.show()

    @classmethod
    def tearDownClass(cls):
        from PySide6.QtCore import QEvent
        from modules.i18n import set_language
        set_language("en")
        cls.win.close()
        cls.win.deleteLater()
        cls.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        for p in cls._patches:
            p.stop()

    def _sheets(self):
        from hud.sheet import HudSheet
        return [s for s in self.win.centralWidget().findChildren(HudSheet) if not s.isHidden()]

    def _pump(self, n=20):
        for _ in range(n):
            self.app.processEvents()

    def test_restart_question_after_settings_closed(self):
        from unittest import mock
        w, sp = self.win, self.win.settings
        w.open_settings()
        sp.show_tab("about")                                 # taal staat bij Over
        self._pump()
        grp, setter = sp.editors["language"]
        nl = next(b for b in grp.buttons() if b.property("lang_code") == "nl")
        nl.setChecked(True)                                  # = klik op "Nederlands"
        sp._apply_timer.stop()
        sp._apply_now()
        self._pump()
        self.assertEqual(self.cfg.language, "nl")
        self.assertEqual(self._sheets(), [])                 # nog niets vragen in Instellingen
        with mock.patch.object(w, "restart_app") as restart:
            sp.close_sheet(save=True)
            self._pump()
            sheets = self._sheets()
            self.assertEqual(len(sheets), 1)                 # nu de vraag, als HUD-sheet
            sheets[0].cancel()                               # "Later"
            self._pump()
            restart.assert_not_called()
            w._ask_language_restart()                        # niet nog een keer vragen
            self.assertEqual(self._sheets(), [])
        setter("nl")
        self.assertTrue(nl.isChecked())                      # rondje volgt de code (was 'ne')

    def test_back_to_start_language_asks_nothing(self):
        w = self.win
        self.cfg.language = w._start_lang
        w._asked_lang = None
        w._ask_language_restart()
        self.assertEqual(self._sheets(), [])


if __name__ == "__main__":
    unittest.main()
