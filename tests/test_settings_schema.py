"""Pariteit: het HUD-instellingenscherm heeft elk veld van het v5-venster."""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.config import AppConfig
from modules.i18n import get_language, set_language, tr
from hud import settings_schema as SS
from hud.strings import _T

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _v5_fields() -> set:
    """Velden die het v5-venster bewaart (de argumenten van _collect_cfg)."""
    with open(os.path.join(ROOT, "modules", "settings_dialog.py"), encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def _collect_cfg"):]
    body = body[:body.index("\n    def ", 10)]
    return set(re.findall(r"^\s{12}(\w+)\s*=", body, re.M))


class SettingsSchemaTests(unittest.TestCase):

    def test_every_v5_field_has_a_place(self):
        v5 = _v5_fields()
        self.assertGreater(len(v5), 60)                       # sanity: de parser vond ze
        missing = v5 - SS.covered_attrs() - SS.HANDLED_ELSEWHERE
        self.assertEqual(missing, set(), f"ontbreekt in het HUD-scherm: {sorted(missing)}")

    def test_every_schema_field_exists_in_config(self):
        cfg = AppConfig()
        for f in SS.all_fields():
            self.assertTrue(hasattr(cfg, f.attr), f.attr)
            for extra in f.also_set:
                self.assertTrue(hasattr(cfg, extra), extra)

    def test_no_field_twice(self):
        attrs = [f.attr for f in SS.all_fields()]
        self.assertEqual(len(attrs), len(set(attrs)))

    def test_labels_exist_in_both_languages(self):
        keys = set()
        for tab in SS.build():
            keys.add(tab.title)
            for sec in tab.sections:
                keys.add(sec.title)
                if sec.note:
                    keys.add(sec.note)
                for f in sec.fields:
                    keys.add(f.label)
                    if f.tip:
                        keys.add(f.tip)
                    for _v, lbl in f.options:
                        if isinstance(lbl, str) and ("." in lbl) and " " not in lbl \
                                and not lbl[0].isdigit():
                            keys.add(lbl)
        old = get_language()
        try:
            for lang in ("en", "nl"):
                set_language(lang)
                for k in keys:
                    if k.startswith("6:"):
                        self.assertTrue(k[2:] in _T[lang], f"{lang}: {k}")
                    else:
                        self.assertNotEqual(tr(k), k, f"{lang}: v5-sleutel {k} bestaat niet")
        finally:
            set_language(old)


class SettingsLabelRenderTests(unittest.TestCase):

    def test_label_helper_translates_every_field(self):
        from hud.settings_page import L
        old = get_language()
        try:
            for lang in ("en", "nl"):
                set_language(lang)
                for f in SS.all_fields():
                    text = L(f.label)
                    self.assertNotEqual(text, f.label.replace("6:", ""), f"{lang}: {f.label}")
                    self.assertNotIn("_", text.split(" ")[0], f"{lang}: {f.label} → {text}")
        finally:
            set_language(old)


if __name__ == "__main__":
    unittest.main()
