"""Rooktests van de Bands- en Console-schermen met de echte kern (offscreen, geen netwerk)."""

import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

if not os.environ.get("HAMIOS6_HOME"):
    # Deze test maakt vensters en de kern aan; zonder omleiding kan er naar de
    # echte config geschreven worden. Draai de tests via run_tests.py.
    raise unittest.SkipTest("run via run_tests.py (sets HAMIOS6_HOME)")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])        # first: hud.settings_page asks for fonts on import

import hud.console_page
import hud.settings_page
import hud.core
import hud.map_page
import hud.window
from modules.config import AppConfig
from hud.bands_model import RADAR_BANDS
from hud import style as S
from hud.cat_controller import CatController
from hud.console_model import Workable
from hud.core import Core
from hud.window import HudWindow

from tests.test_hamlib import LIST as H_LIST
from hud.strings import t as t_


class HudPagesTests(unittest.TestCase):

    def setUp(self):
        for mod in (hud.core, hud.window, hud.map_page, hud.console_page):
            p = mock.patch.object(mod, "save_config", lambda *a, **k: None)
            p.start()
            self.addCleanup(p.stop)
        # geen netwerk in tests: NOAA-ophaalronde uitzetten
        p = mock.patch("modules.charts.NoaaDataManager.refresh", lambda self: None)
        p.start()
        self.addCleanup(p.stop)
        self.cfg = AppConfig()
        self.cat = CatController(self.cfg)
        self.core = Core(self.cfg, self.cat)
        self.win = HudWindow(self.cfg, cat=self.cat, core=self.core)
        self.win.resize(1600, 1000)
        self.win.show()
        _app.processEvents()

    def test_ft950_button_opens_and_closes_with_hamios(self):
        self.win.dock.select("console")
        btn = self.win.views["console"].dock_buttons()["ft950"]
        self.assertTrue(btn.isVisible())
        btn.click()
        w = self.win.ft950_window
        self.assertTrue(w.isVisible() and w.isWindow())
        self.assertIn("CAT", w.status.text())                    # CAT is off: says so
        btn.click()
        self.assertIs(self.win.ft950_window, w)                  # the same window again
        self.win.close()
        self.assertFalse(w.isVisible())
        self.assertEqual(len(self.cfg.dialog_geometries["Ft950Window"]), 4)

    def tearDown(self):
        self.win.close()
        # kern en venster echt opruimen: anders leven timers en signalen door
        # in volgende tests (netwerk, verwijderde schermen)
        self.core.data_mgr.stop()
        for obj in (self.win, self.core, self.cat):
            obj.deleteLater()
        from PySide6.QtCore import QCoreApplication, QEvent
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        _app.processEvents()
        import gc
        gc.collect()

    def test_bands_page_fills_radar_and_rows(self):
        self.win.dock.select("bands")
        page = self.win.views["bands"]
        page.recalc()
        self.assertEqual(list(page.radar.grid), RADAR_BANDS)
        self.assertEqual(set(page.rows), set(RADAR_BANDS))
        self.assertTrue(page.rows["20m"].pct.text().endswith("%"))
        self.assertTrue(page.rows["20m"].try_btn.text())

    def test_bands_tune_without_cat_says_so(self):
        page = self.win.views["bands"]
        page._tune("FT8", 14074.0)
        self.assertIn("CAT", page.toast.text())

    def test_console_rig_follows_cat(self):
        self.win.dock.select("console")
        page = self.win.views["console"]
        self.assertFalse(page.rig.band_btns["20m"].isEnabled())     # CAT uit
        self.cat._from_thread.emit(14_074_000)
        _app.processEvents()
        self.assertIn("14.074", page.rig.freq.text())
        self.assertTrue(page.rig.band_btns["20m"].isChecked())
        self.assertTrue(page.rig.band_btns["20m"].isEnabled())

    def test_console_mode_row_and_compact_s_meter(self):
        self.win.dock.select("console")
        page = self.win.views["console"]
        rig = page.rig
        self.assertEqual(list(rig.mode_btns), ["LSB", "USB", "CW", "CW-R", "AM", "FM", "RTTY", "DATA"])
        self.assertFalse(rig.mode_btns["USB"].isEnabled())                # CAT off
        self.cat._from_thread.emit(14_074_000)
        _app.processEvents()
        self.assertTrue(rig.mode_btns["USB"].isEnabled())
        self.cat.mode = "FT8"                                             # a digital work mode -> DATA lit
        rig.refresh()
        self.assertTrue(rig.mode_btns["DATA"].isChecked())
        self.cat.mode = "LSB"
        rig.refresh()
        self.assertTrue(rig.mode_btns["LSB"].isChecked())
        self.assertFalse(rig.mode_btns["DATA"].isChecked())
        self.cat.mode = "CW"                                              # CW: USB shown as its sideband (dashed)
        rig.refresh()
        self.assertTrue(rig.mode_btns["CW"].isChecked())
        self.assertIn("dashed", rig.mode_btns["USB"].styleSheet())
        self.assertNotIn("dashed", rig.mode_btns["LSB"].styleSheet())
        self.cat.mode = "CW-R"
        rig.refresh()
        self.assertIn("dashed", rig.mode_btns["LSB"].styleSheet())
        self.assertNotIn("dashed", rig.mode_btns["USB"].styleSheet())
        self.cat.mode = "LSB"
        rig.refresh()
        self.assertNotIn("dashed", rig.mode_btns["LSB"].styleSheet())
        self.assertLessEqual(rig.smeter.height(), 8)                      # the S-meter is a small card now
        rig.set_meters({"s": 160, "tx": False})
        self.assertTrue(rig.s_val.text().startswith("S9+"))

    def test_console_select_station_and_watchlist(self):
        page = self.win.views["console"]
        w = Workable("K3IE", 40.0, -76.0, 21045.0, "15m", 80, 290, 6000, "YO9HP", "United States")
        page._pick(w)
        self.assertEqual(page.station.call.text(), "K3IE")
        self.assertEqual(len(page.station.bars.vals), 12)
        page.station._watch()
        self.assertIn("K3IE", self.cfg.watchlist)
        page.station._tune()                                      # zonder CAT: nette melding
        self.assertTrue(page.station.msg.text())

    def test_overview_popup_from_dock_on_every_view(self):
        dock, pop = self.win.dock, self.win.overview_popup
        self.assertIsNotNone(pop)
        dock.overview.setChecked(True)
        for key in ("map", "bands", "console", "space"):
            dock.select(key)
            self.assertTrue(pop.isVisible(), key)
            self.assertTrue(dock.overview.isVisible(), key)
        self.assertLessEqual(pop.geometry().bottom(), dock.geometry().top())
        from hud.overview_popup import HudPropTips
        self.assertIsInstance(pop.tips, HudPropTips)          # HUD-kaartjes, geen v5-blokken
        self.assertEqual(HudPropTips.CARD_H, 0)               # zo hoog als de tekst
        self.assertLessEqual(pop.height(), max(140, pop.preferred_height(pop.width())))
        pop.hide_popup()                                      # kruisje
        self.assertFalse(pop.isVisible())
        self.assertFalse(dock.overview.isChecked())

    def test_path_tab_follows_path_layer(self):
        self.win.dock.select("map")
        side = self.win.views["map"].side
        side.select("path")
        self.core.set_layer("show_path", False)
        self.assertFalse(side.path_off.isHidden())                 # only the hint
        self.assertTrue(side._path_w.isHidden())
        self.core.set_layer("show_path", True)
        self.assertTrue(side.path_off.isHidden())
        self.assertFalse(side._path_w.isHidden())

    def test_path_forecast_square_cells_and_fitting_panel(self):
        self.win.resize(1600, 1000)
        self.win.dock.select("map")
        page = self.win.views["map"]
        side = page.side
        side.select("spots")
        _app.processEvents()
        page.update_layout()
        self.assertEqual(side.height(), page.height())        # tabellen: volle hoogte
        side.select("path")
        self.core.map.show_path(-33.87, 151.21, "VK2")
        for _ in range(5):
            _app.processEvents()
        page.update_layout()
        grid = side._path_w._grid
        cw, ch = grid._geom()
        self.assertEqual(cw, ch)                              # vierkantjes
        self.assertLess(side.height(), page.height())         # paneel zo hoog als de inhoud
        self.assertGreaterEqual(side.height(), grid.height())

    def test_mouse_reaches_map_between_panels(self):
        """Hover (landprefixen), klikken en zoomen: de muis moet bij de kaart komen."""
        from PySide6.QtCore import QPoint
        self.win.resize(1600, 1000)
        for key in ("map", "sats"):
            self.win.dock.select(key)
            _app.processEvents()
            w = self.win._root.childAt(QPoint(800, 600))
            chain = []
            while w is not None:
                chain.append(w)
                w = w.parentWidget()
            self.assertIn(self.win.map, chain, key)
        self.win.dock.select("bands")                         # geen kaartscherm: geen gat
        _app.processEvents()
        self.assertTrue(self.win.stack.mask().isEmpty())

    def test_sats_page_and_manager(self):
        self.win.dock.select("sats")
        page = self.win.views["sats"]
        self.assertTrue(self.win.map.isVisible())             # echte kaart achter Sats
        self.assertTrue(self.cfg.sat_visible)                 # satellietlaag gaat aan
        self.assertIn(page.btn_manage, [self.win.dock._panel_lay.itemAt(i).widget()
                                        for i in range(self.win.dock._panel_lay.count())])
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        from hud.sheet import HudSheet
        self.core.open_sat_dialog(self.win)
        dlg = self.core._sat_dlg
        self.assertIsNotNone(dlg)
        sheets = self.win.centralWidget().findChildren(HudSheet)
        self.assertEqual(len(sheets), 1)                      # HUD-sheet, geen los venster
        self.assertFalse(dlg.isWindow())
        self.core.open_sat_dialog(self.win)                   # tweede klik: geen tweede sheet
        self.assertEqual(len(self.win.centralWidget().findChildren(HudSheet)), 1)
        dlg.reject()                                          # Annuleren sluit de sheet
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertIsNone(self.core._sat_dlg)
        self.assertEqual(self.win.centralWidget().findChildren(HudSheet), [])

    def test_cat_log_opens_as_sheet(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        from hud.sheet import HudSheet
        self.win.dock.select("console")
        page = self.win.views["console"]
        page._open_log()
        sheets = self.win.centralWidget().findChildren(HudSheet)
        self.assertEqual(len(sheets), 1)
        self.assertFalse(page._log_win.isWindow())
        sheets[0].cancel()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertIsNone(page._log_win)
        page._open_log()                                      # eigen Sluiten-knop van het v5-venster
        page._log_win.close()
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertEqual(self.win.centralWidget().findChildren(HudSheet), [])
        self.assertIsNone(page._log_win)

    def test_v5_texts_use_v6_wording(self):
        from modules.i18n import _S
        for lang in ("en", "nl"):
            for key in ("dop.none", "pass.none_selected"):
                self.assertNotIn("🛰", _S[lang][key])

    def test_listen_tabs_build_lazily_without_close_button(self):
        self.win.dock.select("listen")
        page = self.win.views["listen"]
        self.assertEqual(set(page._built), {"eibi"})
        page.select("digital")
        self.assertEqual(set(page._built), {"eibi", "digital"})
        from PySide6.QtWidgets import QPushButton
        for w in page._built.values():
            texts = [b.text().lower() for b in w.findChildren(QPushButton) if b.isVisibleTo(w)]
            self.assertNotIn("close", texts)

    def test_space_page_panels(self):
        self.win.dock.select("space")
        page = self.win.views["space"]
        self.assertEqual(page.chart_stack.count(), 6)          # 6.2: Model vs reality als tabblad
        page.chart_buttons[2].click()
        self.assertEqual(page.chart_stack.currentIndex(), 2)

    def test_dock_fits_all_view_names(self):
        for v in ("map", "sats", "console", "listen"):
            self.win.dock.select(v)
            for b in self.win.dock.buttons.values():
                self.assertGreaterEqual(b.width(), b.sizeHint().width() - 1, (v, b.text()))

    def test_settings_screen_tabs_fields_and_live_apply(self):
        self.win.open_settings()
        scr = self.win.settings
        self.assertFalse(scr.isHidden())
        self.assertEqual(len(scr.nav_buttons), 8)
        for key in scr.nav_buttons:                              # elk tabblad bouwt zonder fouten
            scr.show_tab(key)
        scr.show_tab("station")
        w, _set = scr.editors["callsign"]
        w.setText("pa0tst")
        w.textEdited.emit("pa0tst")
        self.assertEqual(self.cfg.callsign, "PA0TST")
        scr._locator("JO21DN")                                    # locator vult lat/lon
        self.assertAlmostEqual(self.cfg.qth_lat, 51.5, delta=0.2)
        self.assertAlmostEqual(self.cfg.qth_lon, 4.25, delta=0.2)
        scr.show_tab("alerts")
        k_en, _ = scr.editors["k_alert_en"]
        k_spin, _ = scr.editors["k_alert"]
        k_en.setChecked(False)
        self.assertFalse(k_spin.isEnabled())                      # afhankelijk veld volgt
        k_en.setChecked(True)
        self.assertTrue(k_spin.isEnabled())
        scr.close_sheet()
        self.assertTrue(scr.isHidden())

    def test_settings_close_reverts_save_keeps(self):
        self.win.open_settings()
        scr = self.win.settings
        old = self.cfg.callsign
        w, _set = scr.editors["callsign"]
        w.setText("pa9zzz")
        w.textEdited.emit("pa9zzz")
        self.assertEqual(self.cfg.callsign, "PA9ZZZ")        # direct zichtbaar (voorbeeld)
        scr.close_sheet(save=False)                          # Sluiten: terug
        self.assertEqual(self.cfg.callsign, old)
        self.win.open_settings()
        w, _set = scr.editors["callsign"]
        w.setText("pa9zzz")
        w.textEdited.emit("pa9zzz")
        scr.close_sheet(save=True)                           # Opslaan en sluiten: blijft
        self.assertEqual(self.cfg.callsign, "PA9ZZZ")
        self.cfg.callsign = old

    def test_settings_height_follows_content(self):
        self.win.resize(1600, 1000)
        self.win.open_settings()
        scr = self.win.settings
        scr.show_tab("station")
        for _ in range(3):
            _app.processEvents()
        self.win._layout()
        avail = self.win._root.height() - (S.MARGIN + S.TOPBAR_H + S.MARGIN) - S.MARGIN
        self.assertLessEqual(scr.height(), avail)
        self.assertLessEqual(scr.width(), S.SETTINGS_MAX_W)
        self.assertGreaterEqual(scr.height(), scr._nav.sizeHint().height())
        scr.close_sheet()

    def test_layers_popup_on_top_of_overview(self):
        self.win.dock.select("map")
        page = self.win.views["map"]
        page.btn_layers.setChecked(True)
        self.win.dock.overview.setChecked(True)
        kids = [c for c in self.win._root.children() if c in (page.layers, self.win.overview_popup)]
        self.assertIs(page.layers.parentWidget(), self.win._root)
        self.assertEqual(kids[-1], page.layers)               # Lagen ligt bovenop
        self.win.dock.select("bands")
        self.assertFalse(page.layers.isVisible())             # niet op andere schermen
        self.win.dock.select("map")
        self.assertTrue(page.layers.isVisible())
        page.btn_layers.setChecked(False)
        self.win.dock.overview.setChecked(False)

    def test_settings_search_and_presets(self):
        self.win.open_settings()
        scr = self.win.settings
        scr.search.setText("baud")
        self.assertIn("cat_baud", scr.editors)
        self.assertIn("rotor_baud", scr.editors)
        scr.search.clear()
        scr.show_tab("cat")
        scr._preset("Yaesu (FT-950/2000/DX/3000/5000)", 38400, 8, "Geen", "2")
        self.assertEqual(self.cfg.cat_baud, 38400)
        self.assertEqual(scr.editors["cat_baud"][0].currentData(), 38400)
        scr.show_tab("lightning")
        r, _ = scr.editors["lightning_radius"]
        r.setValue(250)
        self.assertEqual(self.cfg.lightning_beep_r, 250)           # zelfde waarde, zoals v5

    def test_lightning_zones_are_independent_of_the_feed(self):
        self.cfg.lightning_radius, self.cfg.lightning_warn_radius = 500, 1000
        m = self.core.map
        with mock.patch.object(m, "set_lightning_enabled"), \
                mock.patch.object(m, "set_lightning_radius") as alert, \
                mock.patch.object(m, "set_lightning_beep_radius") as warn:
            for feed in (False, True):
                self.cfg.show_lightning = feed
                self.core.apply_settings(self.cfg)
                for attr, circle, km in (("show_lightning_alert_zone", alert, 500),
                                         ("show_lightning_warn_zone", warn, 1000)):
                    self.core.set_layer(attr, True)
                    circle.assert_called_with(km)
                    self.core.set_layer(attr, False)
                    circle.assert_called_with(0)

    def test_saved_cat_settings_fall_back(self):
        from modules import cat_setups as CS
        from hud.settings_page import SettingsScreen
        self.addCleanup(lambda: os.path.exists(CS.path()) and os.remove(CS.path()))
        self.cfg.cat_radio_type, self.cfg.cat_port, self.cfg.cat_baud = "Yaesu (FT-950/2000/DX/3000/5000)", "COM5", 38400
        scr = SettingsScreen(self.core, self.win)
        scr.show_tab("cat")
        scr._cs_save()
        self.assertEqual(scr.cs_msg.text(), t_("catsave.need_name"))       # no name: says so
        self.assertEqual(CS.load(), [])
        scr.cs_name.setText("FT-950 werkt")
        scr._cs_save()
        self.assertEqual([d["name"] for d in CS.load()], ["FT-950 werkt"])
        self.assertEqual(CS.describe(CS.load()[0]["values"]), "Yaesu (FT-950/2000/DX/3000/5000) · COM5 · 38400")
        self.cfg.cat_radio_type, self.cfg.cat_port, self.cfg.cat_baud = "Hamlib (300+ radios)", "COM9", 4800
        scr._cs_use("FT-950 werkt")                                     # back to what worked
        self.assertEqual((self.cfg.cat_radio_type, self.cfg.cat_port, self.cfg.cat_baud),
                         ("Yaesu (FT-950/2000/DX/3000/5000)", "COM5", 38400))
        self.assertEqual(scr.editors["cat_baud"][0].currentData(), 38400)
        with mock.patch("hud.settings_page.QMessageBox.question",
                        return_value=hud.settings_page.QMessageBox.StandardButton.Yes):
            scr._cs_del("FT-950 werkt")
        self.assertEqual(CS.load(), [])
        scr.deleteLater()

    def test_settings_hamlib_brand_and_model(self):
        from modules import hamlib as H
        from hud.settings_page import SettingsScreen
        ms = H.parse_models(H_LIST)
        with mock.patch.object(H, "find_rigctld", return_value="rigctld"), \
                mock.patch.object(H, "list_models", return_value=ms), \
                mock.patch.object(H, "version", return_value="Hamlib 4.7"):
            self.cfg.cat_radio_type = "Yaesu (FT-950/2000/DX/3000/5000)"
            scr = SettingsScreen(self.core, self.win)
            scr.show_tab("cat")
            self.assertTrue(scr.hl_box.isHidden())                    # alleen bij Hamlib
            w = scr.editors["cat_radio_type"][0]
            w.setCurrentIndex(w.findData("Hamlib (300+ radios)"))
            self.assertFalse(scr.hl_box.isHidden())
            self.assertEqual(scr.hl_brand.itemText(scr.hl_brand.count() - 1), "Hamlib")
            scr.hl_brand.setCurrentText("Icom")
            self.assertEqual((self.cfg.cat_hamlib_model, self.cfg.cat_hamlib_name), (3073, "Icom IC-7300"))
            self.assertIn("beta", scr.hl_model.itemText(1))
            scr.hl_model.setCurrentIndex(1)
            self.assertEqual(self.cfg.cat_hamlib_model, 3094)
            self.assertEqual(self.cat.radio_name, "Icom IC-7300MK2")
            scr.deleteLater()

    def test_core_apply_settings_copies_new_object(self):
        from dataclasses import replace
        self.core.apply_settings(replace(self.cfg, callsign="PA0TST", grat_step=10))
        self.assertEqual(self.cfg.callsign, "PA0TST")
        self.assertEqual(self.cfg.grat_step, 10)

    def test_cat_reconnects_only_when_cat_settings_change(self):
        from dataclasses import replace
        with mock.patch.object(self.cat, "apply_config") as ap:
            self.core.apply_settings(replace(self.cfg, grat_step=20))
            ap.assert_not_called()
            self.core.apply_settings(replace(self.cfg, cat_port="COM7"))
            ap.assert_called_once()

    def test_alerts_popup_counts_and_lists(self):
        pop = self.win.alerts_popup
        self.core.alerts.add("⚡", "Lightning test", "#fff", "src")
        self.assertEqual(self.core.alerts.unread, 1)
        pop.aw.add_alert("☀", "K-storm test", "#fff", "noaa")     # zoals het v5-paneel zelf doet
        self.assertEqual(self.core.alerts.unread, 2)
        self.win.topbar.bell.click()
        self.assertFalse(pop.isHidden())
        self.assertEqual(self.core.alerts.unread, 0)

    def test_menu_actions_exist(self):
        import os
        from modules._appdir import APP_DIR
        self.assertTrue(callable(self.win.open_help))
        self.assertTrue(callable(self.win.open_antenna_designer))
        self.assertEqual(set(self.win.current_layout_dict()), {"__window__", "__hud__"})

    def test_splash_follows_startup_and_finishes(self):
        from hud.splash import SplashScreen, STEPS
        sp = SplashScreen(self.cfg)
        done = []
        sp.finished.connect(lambda: done.append(1))
        sp.attach(self.core, self.cat)
        self.assertEqual(sp.steps["cat"].state, "off")          # CAT staat uit
        self.core.solar_updated.emit({"sfi": "99", "k_index": "1"})
        self.assertEqual(sp.steps["noaa"].state, "ok")
        self.assertIn("SFI 99", sp.steps["noaa"].note.text())
        for k in STEPS:
            if not sp.steps[k].done:
                sp.set_step(k, "ok")
        self.assertAlmostEqual(sp.bar.f, 1.0)
        sp.finish()                                             # klik/Enter/alles klaar
        sp.finish()                                             # twee keer: één signaal
        self.assertEqual(done, [1])
        sp.deleteLater()

    def test_splash_greeting_and_last_session(self):
        from hud.splash import SplashScreen
        self.cfg.callsign, self.cfg.last_session = "PA0TST", "22 Nov 15:30"
        sp = SplashScreen(self.cfg)
        self.assertTrue(sp._greeting().endswith("PA0TST"))
        self.assertIn("22 Nov 15:30", sp._station_line())
        sp.show_again.setChecked(False)
        self.assertFalse(self.cfg.show_splash)
        sp.finish()
        sp.deleteLater()

    def test_panel_transparency_slider(self):
        from hud import style as S
        from PySide6.QtWidgets import QSlider
        self.win.open_settings()
        scr = self.win.settings
        scr.show_tab("map")
        w, _set = scr.editors["panel_transparency"]
        sl = w.findChild(QSlider)
        sl.setValue(60)                                           # 60 % doorzichtig
        self.assertEqual(self.cfg.panel_transparency, 60)
        self.assertEqual(S.GLASS_FILL.alpha(), round(255 * 0.4))
        self.cfg.panel_transparency = -1                          # terug: per kaartstijl
        self.win.apply_glass()
        self.assertNotEqual(S.GLASS_FILL.alpha(), round(255 * 0.4))
        scr.hide()

    def test_dock_same_width_everywhere_and_fits(self):
        self.win.dock.select("map")
        wide = self.win.dock.width()
        self.win.dock.select("listen")
        self.assertEqual(self.win.dock.width(), wide)              # zelfde knoppen: niets verspringt
        self.win.resize(1280, 800)                                  # kleinste venster: compact, past
        self.win._layout()
        self.assertLessEqual(self.win.dock.width(), self.win.centralWidget().width())

    def test_dock_fits_with_wide_letters(self):
        """Seven names in a wide font (the Windows test machine has no fonts: 13 px per letter)."""
        dock = self.win.dock
        try:
            names = dock.fit_width(5000)
            last = names
            for room in (names - 1, names - 160, names - 260, 800):
                w = dock.fit_width(room)
                self.assertLessEqual(w, room)
                dock.resize(w, dock.height())
                QApplication.processEvents()
                right = max(b.mapTo(dock, b.rect().topRight()).x() for b in dock.buttons.values())
                left = dock.overview.mapTo(dock, dock.overview.rect().topLeft()).x()
                self.assertLess(right, left)                              # names not over the next button
                last_b = dock._panel_lay.itemAt(dock._panel_lay.count() - 1).widget()
                self.assertLess(last_b.mapTo(dock, last_b.rect().topRight()).x(), w)
                self.assertLessEqual(w, last)
                last = w
            self.assertTrue(dock.buttons["map"].toolTip())                # icons only: name as tooltip
            self.assertEqual(dock.fit_width(5000), names)                 # and back again
            self.assertFalse(dock.buttons["map"].toolTip())
        finally:
            self.win._layout()


if __name__ == "__main__":
    unittest.main()
