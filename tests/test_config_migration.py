"""Oude instellingen: de bliksemzones stonden vóór 6.3.2 vast aan de Blitzortung-feed."""

import json
import os
import sys
import tempfile
import unittest
from dataclasses import asdict
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import config as C

ALERT, WARN = "show_lightning_alert_zone", "show_lightning_warn_zone"


class LightningZoneMigrationTests(unittest.TestCase):

    def _load(self, data: dict) -> C.AppConfig:
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "hamios_config.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
            with mock.patch.object(C, "_CONFIG_FILE", path):
                return C.load_config()

    def test_feed_off_hides_the_zones_in_every_layer_profile(self):
        cfg = self._load({"show_lightning": False, ALERT: True, WARN: True,
                          "layer_profiles": {"sats": {ALERT: True, WARN: True, "show_sun": True}}})
        self.assertFalse(cfg.show_lightning_alert_zone or cfg.show_lightning_warn_zone)
        self.assertEqual(cfg.layer_profiles["sats"], {ALERT: False, WARN: False, "show_sun": True})

    def test_feed_on_keeps_the_zones(self):
        cfg = self._load({"show_lightning": True, WARN: False})
        self.assertTrue(cfg.show_lightning_alert_zone)          # was de standaard
        self.assertFalse(cfg.show_lightning_warn_zone)

    def test_runs_only_once(self):
        cfg = self._load({"show_lightning": False, ALERT: True})
        cfg.show_lightning_alert_zone = True                    # daarna zelf aangezet
        self.assertTrue(self._load(asdict(cfg)).show_lightning_alert_zone)

    def test_new_install_shows_no_alert_circle(self):
        self.assertFalse(self._load({}).show_lightning_alert_zone)


if __name__ == "__main__":
    unittest.main()
