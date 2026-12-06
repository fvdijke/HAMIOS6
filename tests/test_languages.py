"""Duits en Frans: elke Engelse tekst heeft een vertaling met dezelfde {placeholders}."""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import i18n
from hud import strings
from hud import strings_de, strings_fr
from modules import i18n_de, i18n_fr

_PH = re.compile(r"\{[^{}]*\}")


def _ph(s):
    return sorted(_PH.findall(s))


class LanguageParityTests(unittest.TestCase):

    def _check(self, en, other, name):
        keys = set(en) - {"app.version"}
        self.assertEqual(keys - set(other), set(), f"{name}: ontbrekende sleutels")
        self.assertEqual(set(other) - set(en), set(), f"{name}: onbekende sleutels")
        bad = [k for k in other if _ph(other[k]) != _ph(en[k])]
        self.assertEqual(bad, [], f"{name}: placeholders wijken af")
        empty = [k for k, v in other.items() if en[k].strip() and not v.strip()]
        self.assertEqual(empty, [], f"{name}: lege vertalingen")

    def test_hud_de(self):
        self._check(strings._T["en"], strings_de.T, "strings_de")

    def test_hud_fr(self):
        self._check(strings._T["en"], strings_fr.T, "strings_fr")

    def test_v5_de(self):
        self._check(i18n._S["en"], i18n_de.S, "i18n_de")

    def test_v5_fr(self):
        self._check(i18n._S["en"], i18n_fr.S, "i18n_fr")

    def test_placeholders_format(self):
        # elke tekst met placeholders moet met de Engelse argumenten te formatteren zijn
        for en, mods in ((strings._T["en"], (strings_de.T, strings_fr.T)),
                         (i18n._S["en"], (i18n_de.S, i18n_fr.S))):
            for d in mods:
                for k, v in d.items():
                    names = {m.strip("{}").split(":")[0].split("!")[0] for m in _PH.findall(v)}
                    if not names or not all(n.isidentifier() for n in names):
                        continue
                    kw = {n: 1 for n in names}
                    v.format(**kw)


class SetLanguageTests(unittest.TestCase):

    def tearDown(self):
        i18n.set_language("en")

    def test_languages_listed(self):
        self.assertEqual(i18n.LANGUAGES, ("en", "nl", "de", "fr"))
        for lang in i18n.LANGUAGES:
            self.assertIn(lang, i18n.LANGUAGE_NAMES)

    def test_german(self):
        i18n.set_language("de")
        self.assertEqual(i18n.get_language(), "de")
        self.assertEqual(i18n.tr("app.cancel"), "Abbrechen")
        self.assertEqual(strings.t("lang.later"), "Später")
        self.assertEqual(i18n.tr("app.version"), i18n._S["en"]["app.version"])

    def test_french(self):
        i18n.set_language("fr")
        self.assertEqual(i18n.tr("app.cancel"), "Annuler")
        self.assertEqual(strings.t("lang.later"), "Plus tard")

    def test_compass_points(self):
        from modules.sat_passes import compass
        for lang, east, west in (("en", "E", "W"), ("nl", "O", "W"), ("de", "O", "W"), ("fr", "E", "O")):
            i18n.set_language(lang)
            self.assertEqual((compass(90), compass(270)), (east, west), lang)

    def test_unknown_language_falls_back_to_english(self):
        i18n.set_language("xx")
        self.assertEqual(i18n.get_language(), "en")
        self.assertEqual(i18n.tr("app.cancel"), "Cancel")

    def test_missing_key_falls_back_to_english(self):
        i18n.set_language("de")
        i18n._S["en"]["zz.test_only"] = "English only"
        try:
            self.assertEqual(i18n.tr("zz.test_only"), "English only")
        finally:
            del i18n._S["en"]["zz.test_only"]


if __name__ == "__main__":
    unittest.main()
