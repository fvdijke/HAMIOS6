"""Ronde 9: vullende achtergrond bij schermschaal, kaartstijl per scherm,
satellietbanen in het Sats-lagenpaneel, bandlijst en plek van het opstartscherm."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class BackdropDprTests(unittest.TestCase):

    def test_cover_fills_logical_size_at_125_percent(self):
        _app()
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QPixmap
        from hud.backdrop import _cover
        src = QPixmap(3840, 2160)
        src.setDevicePixelRatio(1.25)                 # zoals map.grab() bij 125 %
        out = _cover(src, QSize(3072, 1728), 1.25)
        self.assertEqual(out.size(), QSize(3840, 2160))
        self.assertAlmostEqual(out.devicePixelRatio(), 1.25)
        self.assertAlmostEqual(out.width() / out.devicePixelRatio(), 3072)   # vult de breedte


class SplashPlaceTests(unittest.TestCase):

    def test_same_spot_as_boot_image(self):
        _app()
        from PySide6.QtWidgets import QWidget
        from PySide6.QtGui import QGuiApplication
        from hud.splash import place_like_boot
        w = QWidget()
        place_like_boot(w)
        g = QGuiApplication.primaryScreen().geometry()
        # som van de (niet DPI-bewuste) Tk-bootloader: logische pixels, hele scherm
        self.assertEqual(w.x() - g.x(), int(0.5 * (g.width() - 900)))
        self.assertEqual(w.y() - g.y(), int(0.5 * (g.height() - 560)))
        w.deleteLater()


class ViewTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from unittest import mock
        cls.app = _app()
        cls._patches = [mock.patch("hud.core.NoaaDataManager.refresh"),
                        mock.patch("modules.config.save_config"),
                        mock.patch("hud.core.save_config")]
        for p in cls._patches:
            p.start()
        from modules.config import AppConfig
        from hud.cat_controller import CatController
        from hud.core import Core
        from hud.window import HudWindow
        cls.cfg = AppConfig()
        cls.cfg.sat_selected = ["ISS (ZARYA)"]
        cls.cat = CatController(cls.cfg)
        cls.core = Core(cls.cfg, cls.cat)
        cls.win = HudWindow(cls.cfg, cat=cls.cat, core=cls.core)
        cls.win.resize(1400, 900)
        cls.win.show()

    @classmethod
    def tearDownClass(cls):
        from PySide6.QtCore import QEvent
        cls.win.close()
        cls.win.deleteLater()
        cls.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        for p in cls._patches:
            p.stop()

    def test_map_style_per_view(self):
        w, c = self.win, self.cfg
        w.dock.select("map")
        self.app.processEvents()
        self.core.set_map_style("dark")
        w.dock.select("sats")
        self.app.processEvents()
        self.core.set_map_style("contrast")
        w.dock.select("map")
        self.app.processEvents()
        self.assertEqual(c.map_style, "dark")
        self.assertEqual(self.core.map.style, "dark")
        w.dock.select("sats")
        self.app.processEvents()
        self.assertEqual(c.map_style, "contrast")
        w.dock.select("map")

    def test_sats_orbit_controls(self):
        self.win.dock.select("sats")
        self.app.processEvents()
        lp = self.win.views["sats"].layers
        self.assertIsNotNone(lp.orbit_all)
        self.assertIsNone(self.win.views["map"].layers.orbit_all)   # alleen op Sats
        lp.back.setValue(3)
        lp.fwd.setValue(6)
        self.assertEqual((self.cfg.sat_back_h, self.cfg.sat_fwd_h), (3, 6))
        from PySide6.QtWidgets import QAbstractSpinBox
        self.assertEqual(lp.back.buttonSymbols(), QAbstractSpinBox.ButtonSymbols.NoButtons)  # eigen −/+
        lp.back_inc.click()
        lp.fwd_dec.click()
        self.assertEqual((self.cfg.sat_back_h, self.cfg.sat_fwd_h), (4, 5))
        lp.orbit_all.setChecked(True)
        self.assertEqual(self.cfg.sat_path, ["ISS (ZARYA)"])
        lp.orbit_all.setChecked(False)
        self.assertEqual(self.cfg.sat_path, [])
        self.win.dock.select("map")

    def test_update_check_off_is_off_at_start_too(self):
        from unittest import mock
        with mock.patch.object(self.core, "check_update") as chk, mock.patch.dict(self.core.cfg.source_intervals):
            self.core.cfg.source_intervals["update"] = 0
            self.core._first_update()
            self.core._auto_update()
            chk.assert_not_called()
            self.core.cfg.source_intervals["update"] = 6
            self.core._first_update()
            chk.assert_called_once()

    def test_update_button_and_alert(self):
        import tempfile, time
        from unittest import mock
        f = os.path.join(tempfile.mkdtemp(), "version.json")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write('{"version": "99.0.0"}')
        tb = self.win.topbar
        self.assertTrue(tb.update_btn.isHidden())
        with mock.patch.dict(os.environ, {"HAMIOS_UPDATE_URL": f, "HAMIOS_UPDATE_CHECK": "1"}):
            self.core.check_update()
            end = time.time() + 5
            while tb.update_btn.isHidden() and time.time() < end:
                self.app.processEvents()
                time.sleep(0.02)
        self.assertFalse(tb.update_btn.isHidden())
        self.assertIn("99.0.0", tb.update_btn.text())
        self.assertTrue(any("99.0.0" in a.text for a in self.core.alerts.items))
        n = len(self.core.alerts.items)
        self.core._on_update_found("99.0.0")                   # zelfde versie: geen tweede melding
        self.assertEqual(len(self.core.alerts.items), n)

    def test_news_comes_once(self):
        import json, tempfile, time
        from unittest import mock
        def item(i, **kw):
            return dict({"id": i, "title": {"en": f"Title {i}", "nl": f"Titel {i}"}, "text": {"en": "<b>text</b>"}}, **kw)
        f = os.path.join(tempfile.mkdtemp(), "news.json")
        with open(f, "w", encoding="utf-8") as fh:
            json.dump({"news": [item("a", link="https://hamios.space/#download"), item("b")]}, fh)
        card, lst = self.win.news_card, self.win.alerts_popup.news
        self.assertEqual(lst.items, [])
        self.assertTrue(card.isHidden())

        def check():
            with mock.patch.dict(os.environ, {"HAMIOS_NEWS_URL": f, "HAMIOS_UPDATE_URL": f, "HAMIOS_UPDATE_CHECK": "1"}):
                got = []
                self.core.news_available.connect(got.append)
                self.core.check_update()
                end = time.time() + 5
                while not got and time.time() < end:
                    self.app.processEvents()
                    time.sleep(0.02)
                self.core.news_available.disconnect(got.append)
                self.assertTrue(got)
        check()
        self.assertFalse(card.isHidden())
        self.assertTrue(card.title.text().endswith(" a"))
        self.assertEqual(card.text.text(), "<b>text</b>")                     # plain text, never HTML
        from PySide6.QtCore import Qt
        self.assertEqual(card.text.textFormat(), Qt.TextFormat.PlainText)
        self.assertFalse(card.more.isHidden())
        self.assertLess(card.geometry().bottom(), self.win.dock.y())          # above the button bar
        seen = ["a"] if card.isVisible() else []
        self.assertEqual(self.cfg.news_seen, seen)                            # remembered once it is on screen
        self.win.show()
        self.app.processEvents()
        self.assertEqual(self.cfg.news_seen, ["a"])
        check()                                                               # next round: kept once in the list,
        self.assertEqual([n.id for n in lst.items], ["a"])
        self.assertTrue(card.title.text().endswith(" a"))                     # and it stays until closed
        self.assertFalse(card.isHidden())
        from PySide6.QtWidgets import QWidget
        root, late = card.parentWidget(), QWidget(card.parentWidget())
        for w in (self.win.stack, self.win.dock, self.win.alerts_popup, self.win.settings, self.win.help, late):
            w.show()
            w.raise_()                                                        # whatever comes to the front
            self.app.processEvents()
            self.assertIs(root.children()[-1], card, w)                       # the news stays on top
        for w in (self.win.alerts_popup, self.win.settings, self.win.help):
            w.hide()
        late.deleteLater()
        card.close_btn.click()
        self.assertTrue(card.title.text().endswith(" b"))                     # the next message
        self.assertTrue(card.more.isHidden())
        card.close_btn.click()
        self.assertTrue(card.isHidden())
        self.assertEqual(self.cfg.news_seen, ["a", "b"])
        check()
        self.assertTrue(card.isHidden())                                      # shown once: not again
        with open(f, "w", encoding="utf-8") as fh:
            json.dump({"news": [item("c"), item("a"), item("b")]}, fh)
        check()                                                               # a new message does pop up
        self.assertTrue(card.title.text().endswith(" c"))
        card.close_btn.click()
        self.assertTrue(card.isHidden())
        self.assertEqual([n.id for n in lst.items], ["c", "b", "a"])          # read again under the bell
        lst.delete_btns[1].click()                                            # first click only asks
        self.app.processEvents()
        self.assertEqual(len(lst.items), 3)
        lst.delete_btns[1].click()
        self.app.processEvents()
        self.assertEqual([n.id for n in lst.items], ["c", "a"])
        check()
        self.assertTrue(card.isHidden())                                      # deleted: never back
        self.assertEqual([n.id for n in lst.items], ["c", "a"])

    def test_band_list_shows_all_bands(self):
        from modules.propagation import BANDS
        b = self.win.views["map"].layers.band
        self.assertEqual(b.count(), len(BANDS))
        self.assertGreaterEqual(b.maxVisibleItems(), len(BANDS))
        self.assertIn("QAbstractItemView", self.win.views["map"].layers.styleSheet())


class BootImageTests(unittest.TestCase):

    def test_boot_image_matches_splash(self):
        if not os.environ.get("HAMIOS6_HOME"):
            self.skipTest("alleen via run_tests.py")
        _app()
        import tempfile
        from PySide6.QtGui import QImage
        from modules.config import AppConfig
        from hud.splash import SplashScreen, render_boot_image
        s = SplashScreen(AppConfig())
        out = os.path.join(tempfile.mkdtemp(), "boot.png")
        render_boot_image(s, out)
        img = QImage(out)
        self.assertEqual((img.width(), img.height()), (900, 560))   # = opstartscherm, niet verkleind
        alphas = {img.pixelColor(x, y).alpha() for x in range(0, 24) for y in range(0, 24)}
        self.assertLessEqual(alphas, {0, 255})                      # geen halftransparante hoekpixels
        self.assertFalse(any(w.isHidden() for w in s._live_only))  # scherm zelf weer compleet
        s._closed = True
        s.hide()


if __name__ == "__main__":
    unittest.main()
