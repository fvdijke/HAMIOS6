"""Tests voor de HAMIOS 6-help: v6-hoofdstukken, v5-onderwerpen omgezet, geen oude bediening."""

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

from hud import help6

_app = QApplication.instance() or QApplication([])


class Help6Tests(unittest.TestCase):

    def test_v6_chapters_first_in_both_languages(self):
        for lang, first, views in (("en", "Welcome to HAMIOS 6", "🖥 The seven views"),
                                   ("nl", "Welkom bij HAMIOS 6", "🖥 De zeven schermen"),
                                   ("de", "Willkommen bei HAMIOS 6", "🖥 Die sieben Ansichten"),
                                   ("fr", "Bienvenue dans HAMIOS 6", "🖥 Les sept vues")):
            tps = help6.topics(lang)
            self.assertEqual(tps[0][1], first)
            self.assertEqual(sum(1 for c, *_ in tps if c == views), 7, lang)

    def test_same_number_of_topics_en_nl(self):
        self.assertEqual(len(help6.topics("en")), len(help6.topics("nl")))

    def test_german_and_french_follow_english(self):
        from hud import help_de, help_fr
        base = help6._base("en")
        for lang, mod in (("de", help_de), ("fr", help_fr)):
            self.assertEqual([k for k, *_ in mod.TOPICS], [k for k, *_ in base], lang)
            for (k, _c, _t, h), (_k, _bc, _bt, bh) in zip(mod.TOPICS, base):
                self.assertEqual(h.count("<h3>"), bh.count("<h3>"), f"{lang}: {k}")
            tps = help6.topics(lang)
            self.assertEqual(len(tps), len(help6.topics("en")), lang)
            titles = [t for _c, t, _h in tps]
            self.assertEqual(len(titles), len(set(titles)), f"{lang}: dubbel onderwerp")

    def test_old_controls_gone(self):
        for lang in ("en", "nl", "de", "fr"):
            tps = help6.topics(lang)
            titles = [t for _c, t, _h in tps]
            self.assertEqual(len(titles), len(set(titles)), f"{lang}: dubbel onderwerp")
            for gone in ("Panels and layout", "Settings overview", "Layout profiles",
                         "Panelen en indeling", "Instellingen overzicht", "Layout-profielen"):
                self.assertNotIn(gone, titles)
            text = " ".join(h for *_x, h in tps)
            for old in ("🪟 Panels", "🪟 Panelen", "🗺 Overlays"):
                self.assertNotIn(old, text, f"{lang}: {old}")

    def test_every_fix_still_applies(self):
        """Elke gerichte herschrijving moet nog in de v5-tekst passen (anders is v5 gewijzigd)."""
        from modules import help_dialog as H
        for fixes, v5, rep in ((help6._FIX_EN, H._HELP_EN, help6._REPLACE_EN),
                               (help6._FIX_NL, H._HELP, help6._REPLACE_NL)):
            by_title = {t: h for _c, t, h in v5}
            for title, (_new, pairs) in fixes.items():
                self.assertIn(title, by_title)
                html = by_title[title]
                for a, b in rep:
                    html = html.replace(a, b)
                for old, _b in pairs:
                    self.assertIn(old, html, f"{title}: {old[:50]}")

    def test_no_header_references_left(self):
        for lang in ("en", "nl"):
            text = " ".join(h for *_x, h in help6.topics(lang))
            for old in ("in the header", "in de header", "🛰 Satellite", "📡 Antenna",
                        "Alerts panel", "meldingen-paneel"):
                self.assertNotIn(old, text, f"{lang}: {old}")

    def test_v5_data_topics_kept(self):
        titles = {t for _c, t, _h in help6.topics("en")}
        for keep in ("Propagation model", "Ionosondes", "Doppler", "CAT radio interface", "Data sources"):
            self.assertIn(keep, titles)

    def test_help_screen_opens_and_searches(self):
        from hud.help_page import HelpScreen
        from modules.i18n import get_language, set_language
        old = get_language()
        set_language("en")
        self.addCleanup(set_language, old)
        h = HelpScreen()
        h.open_sheet("Bands")
        self.assertIn("Band radar", h.text.toPlainText())
        h.search.setText("doppler")
        self.assertTrue(any("Doppler" in h.list.item(i).text() for i in range(h.list.count())))
        h.search.setText("zzzqqq")
        self.assertIn("Nothing found", h.text.toPlainText())
        h.close_sheet()
        self.assertTrue(h.isHidden())
        h.deleteLater()


if __name__ == "__main__":
    unittest.main()
