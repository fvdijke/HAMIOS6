"""Tests voor hud/v5_import.py — v5-instellingen overnemen zonder v5 te wijzigen."""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.config import AppConfig
from hud import v5_import


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class V5ImportTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.v6 = os.path.join(self.root, "HAMIOS6")
        self.v5cfg = os.path.join(self.root, "HAMIOS", "config", "hamios_config.json")
        os.makedirs(os.path.dirname(self.v5cfg))
        os.makedirs(os.path.join(self.v6, "config"))
        with open(self.v5cfg, "w", encoding="utf-8") as f:
            json.dump({"callsign": "PA0TST", "qth_locator": "JO21dn", "qth_lat": 52.1,
                       "cat_enabled": True, "cat_port": "COM3", "cat_baud": "38400",
                       "watchlist": ["3Y0J", "VK9"], "layouts": {"x": 1},
                       "dialog_geometries": {"y": 2}, "sat_selected": "not-a-list",
                       "unknown_key": 5}, f)

    def tearDown(self):
        self.tmp.cleanup()

    def test_finds_sibling_v5_folder(self):
        with mock.patch.dict(os.environ, {"HAMIOS5_DIR": "", "LOCALAPPDATA": ""}):
            self.assertEqual(v5_import.find_v5_config(self.v6), self.v5cfg)

    def test_never_returns_own_config(self):
        own = os.path.join(self.v6, "config", "hamios_config.json")
        with open(own, "w") as f:
            f.write("{}")
        with mock.patch.dict(os.environ, {"HAMIOS5_DIR": self.v6, "LOCALAPPDATA": ""}):
            self.assertNotIn(os.path.normcase(own),
                             [os.path.normcase(p) for p in v5_import.candidate_paths(self.v6)])

    def test_import_copies_known_fields_only(self):
        cfg = AppConfig()
        before = _sha(self.v5cfg)
        n = v5_import.import_settings(self.v5cfg, cfg)
        self.assertEqual(cfg.callsign, "PA0TST")
        self.assertEqual(cfg.cat_port, "COM3")
        self.assertEqual(cfg.cat_baud, 38400)            # tekst → int
        self.assertTrue(cfg.cat_enabled)
        self.assertEqual(cfg.watchlist, ["3Y0J", "VK9"])
        self.assertEqual(cfg.layouts, {})                # v5-layout niet overnemen
        self.assertEqual(cfg.sat_selected, [])           # verkeerd type → overgeslagen
        self.assertEqual(n, 7)
        self.assertEqual(_sha(self.v5cfg), before)       # v5-bestand onaangeroerd

    def test_marker(self):
        self.assertFalse(v5_import.already_asked(self.v6))
        v5_import.mark_asked(self.v6, self.v5cfg, 3)
        self.assertTrue(v5_import.already_asked(self.v6))


if __name__ == "__main__":
    unittest.main()
