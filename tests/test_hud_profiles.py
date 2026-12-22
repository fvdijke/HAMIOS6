"""Profielen via het echte instellingenscherm (Instellingen → Layout → Profielen):
opslaan, overschrijven, laden en de standaard. De opslaglaag zelf: test_profiel_manager.py."""

import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

if not os.environ.get("HAMIOS6_HOME"):
    raise unittest.SkipTest("run via run_tests.py (sets HAMIOS6_HOME)")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QPushButton

_app = QApplication.instance() or QApplication([])        # first: hud.settings_page asks for fonts on import

import hud.core
import hud.map_page
import hud.settings_page
import hud.window
from hud.cat_controller import CatController
from hud.core import Core
from hud.strings import t
from hud.window import HudWindow
from modules import profiel_manager as PM
from modules.config import AppConfig
from modules.profiel_manager import ProfileManager



class HudProfileTests(unittest.TestCase):

    def setUp(self):
        for p in [mock.patch.object(m, "save_config", lambda *a, **k: None)
                  for m in (hud.core, hud.window, hud.map_page, hud.settings_page)] + [
                  mock.patch("modules.config.save_config", lambda *a, **k: None),
                  mock.patch("modules.charts.NoaaDataManager.refresh", lambda self: None)]:
            p.start()
            self.addCleanup(p.stop)
        self._forget()
        self.addCleanup(self._forget)
        self.cfg = AppConfig()
        self.cat = CatController(self.cfg)
        self.core = Core(self.cfg, self.cat)
        self.win = HudWindow(self.cfg, cat=self.cat, core=self.core)
        self.win.resize(1600, 1000)
        self.win.show()
        _app.processEvents()
        self.st = self.win.settings
        self.st.open_sheet("layout")             # zoals de gebruiker: dit bewaart ook de beginstand

    def tearDown(self):
        self.win.close()
        self.core.data_mgr.stop()
        for obj in (self.win, self.core, self.cat):
            obj.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        _app.processEvents()

    @staticmethod
    def _forget():
        if os.path.exists(PM._PROFILES_FILE):
            os.remove(PM._PROFILES_FILE)

    def _click(self, key: str):
        page = self.st.scroll.widget()           # alleen de huidige inhoud, niet een oude die nog opgeruimd wordt
        next(b for b in page.findChildren(QPushButton) if b.text() == t(key)).click()

    def _save_as(self, name: str):
        self.st.prof_name.setText(name)
        self._click("set6.prof_save")

    def test_save_button_stores_the_profile(self):
        self.cfg.callsign = "PA0TST"
        self._save_as("Contest")
        self.assertEqual(ProfileManager.list_named_profiles(), ["Contest"])
        self.assertEqual(ProfileManager.get_profile("Contest").config["callsign"], "PA0TST")
        self.assertEqual(self.st.status.text(), t("set6.prof_saved", name="Contest"))

    def test_overwrite_and_default(self):
        self._save_as("Contest")
        self.cfg.callsign = "PA0NEW"
        self._click("set6.prof_over")
        self.assertEqual(ProfileManager.get_profile("Contest").config["callsign"], "PA0NEW")
        self._click("set6.prof_default")
        self.assertEqual(ProfileManager.get_default_profile().config["callsign"], "PA0NEW")

    def test_load_restores_settings_layers_and_panels(self):
        page = self.win.views["map"]
        self.cfg.power = "50W"
        self._save_as("Contest")
        self.cfg.power = "400W"
        self.core.set_layer("show_path", False)
        page._show_card("space", False)
        page.btn_brief.setChecked(False)
        self._click("set6.prof_load")
        self.assertEqual(self.cfg.power, "50W")
        self.assertTrue(self.cfg.show_path)
        self.assertFalse(page.space.isHidden())
        self.assertTrue(page.btn_brief.isChecked())
        self.st.close_sheet(save=False)          # Sluiten draait een geladen profiel niet terug
        self.assertEqual(self.cfg.power, "50W")

    def test_failed_write_is_reported_and_keeps_old_profiles(self):
        self._save_as("Contest")
        with mock.patch("modules.profiel_manager.json.dump", side_effect=OSError("vol")):
            self._save_as("Twee")
        self.assertNotEqual(self.st.status.text(), t("set6.prof_saved", name="Twee"))
        self.assertEqual(ProfileManager.list_named_profiles(), ["Contest"])

    def test_about_lists_profiles_without_error_when_there_are_none(self):
        from PySide6.QtWidgets import QLabel

        def line():
            self.st.show_tab("about")
            texts = [w.text() for w in self.st.scroll.widget().findChildren(QLabel)]
            self.assertFalse([x for x in texts if "hamios_layouts" in x])      # v5-bestand, hoort hier niet
            return next(x for x in texts if "hamios_profiles.json" in x)
        self.assertTrue(line().startswith("–"))
        ProfileManager.save_profile("Contest", {}, {})
        self.assertTrue(line().startswith("✔"))


if __name__ == "__main__":
    unittest.main()
