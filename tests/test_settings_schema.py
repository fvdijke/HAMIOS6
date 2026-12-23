"""Pariteit: het HUD-instellingenscherm heeft elk veld van het v5-venster."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.config import AppConfig
from modules.i18n import get_language, set_language, tr
from hud import settings_schema as SS
from hud.strings import _T

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# De velden die het instellingenvenster van versie 5 bewaarde (dat venster zelf bestaat niet meer).
_V5_FIELDS = set("""
    alert_max antenna band_alert band_alert_en band_day_auto callsign callsign_overlay_font_size
    cat_baud cat_civ_addr cat_data_mode cat_databits cat_dtr cat_enabled cat_parity cat_port
    cat_radio_type cat_rts cat_rtscts cat_stopbits custom_theme dx_font_size dx_map_font_size
    grat_step k_alert k_alert_en language lightning_alert_duration lightning_alert_pitch
    lightning_alert_sound_enabled lightning_anim_scale lightning_beep lightning_beep_duration
    lightning_beep_pitch lightning_beep_r lightning_fade lightning_font_size lightning_radius
    lightning_rate lightning_warn_radius maidenhead_font_size mode moon_icon_px
    overlay_font_size power qth_lat qth_locator qth_lon rotor_addr rotor_baud rotor_type
    sat_font_size sat_pass_alert sat_pass_min_el sat_path_width sat_zone_ping show_aurora
    show_dx_spots show_grayline show_lightning show_locator show_moon show_night show_splash
    show_sun snap_grid sun_icon_px theme wspr_font_size xflare_alert_en
""".split())


class SettingsSchemaTests(unittest.TestCase):

    def test_every_v5_field_has_a_place(self):
        v5 = _V5_FIELDS
        self.assertGreater(len(v5), 60)                       # sanity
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
