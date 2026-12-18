"""Hamlib: modellenlijst, opdrachtregel, meters, en (als rigctld er is) de Dummy-radio."""

import os
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import hamlib as H

LIST = """ Rig #  Mfg                    Model                   Version         Status      Macro
     1  Hamlib                 Dummy                   20240709.0      Stable      RIG_MODEL_DUMMY
  1028  Yaesu                  FT-950                  20241118.5      Stable      RIG_MODEL_FT950
  1041  Yaesu                  FT-991                  20241118.5      Stable      RIG_MODEL_FT991
  3073  Icom                   IC-7300                 20250517.14     Stable      RIG_MODEL_IC7300
  3094  Icom                   IC-7300MK2              20250517.14     Beta        RIG_MODEL_IC7300MK2
  2029  Elecraft               K3                      20250515.31     Stable      RIG_MODEL_K3
  9999  ADAT www.adat.ch       ADT-200A                20191206.0      Stable      RIG_MODEL_ADT_200A
"""


def _rigctld() -> str:
    exe = H.find_rigctld()
    return exe if exe and H.list_models(exe) else ""


class ParseTests(unittest.TestCase):
    def test_parse_models(self):
        ms = H.parse_models(LIST)
        self.assertEqual(len(ms), 7)
        self.assertEqual(ms[1], H.Model(1028, "Yaesu", "FT-950", "Stable"))
        self.assertEqual(ms[-1].mfg, "ADAT www.adat.ch")         # namen met spaties
        self.assertEqual(ms[4].status, "Beta")
        self.assertEqual(H.parse_models("garbage"), [])

    def test_brands_and_models(self):
        ms = H.parse_models(LIST)
        self.assertEqual(H.brands(ms), ["ADAT www.adat.ch", "Elecraft", "Icom", "Yaesu", "Hamlib"])
        self.assertEqual([m.model for m in H.models_of(ms, "Icom")], ["IC-7300", "IC-7300MK2"])
        self.assertEqual(ms[1].name, "Yaesu FT-950")

    def test_command_line(self):
        cmd = H.command("rigctld", 1028, "COM5", 38400, 4600, rtscts=True, dtr=True, rts=True)
        self.assertEqual(cmd[:7], ["rigctld", "-m", "1028", "-T", "127.0.0.1", "-t", "4600"])
        self.assertIn("-r", cmd)
        self.assertIn("38400", cmd)
        self.assertIn("--set-conf=serial_handshake=Hardware,dtr_state=ON", cmd)   # geen RTS bij hardware-handshake
        dummy = H.command("rigctld", H.DUMMY, "", 0, 4600)
        self.assertNotIn("-r", dummy)                                              # dummy: geen poort

    def test_meter_scale(self):
        m = H.to_console(strength_db=0, ptt=0)
        self.assertEqual(m["s"], 128)                                 # S9
        self.assertEqual(H.to_console(strength_db=-54)["s"], 0)
        self.assertEqual(H.to_console(strength_db=60)["s"], 255)
        tx = H.to_console(strength_db=0, swr=1.5, alc=0.5, watts=50, ptt=1)
        self.assertEqual((tx["swr"], tx["alc"], tx["pwr"], tx["tx"]), (32, 128, 50, True))
        self.assertFalse(m["tx"])

    def test_find_prefers_configured_path(self):
        with mock.patch("os.path.isfile", lambda p: p == "X:/my/rigctld.exe"):
            self.assertEqual(H.find_rigctld("X:/my/rigctld.exe"), "X:/my/rigctld.exe")


class CreditsTests(unittest.TestCase):
    def test_every_package_is_credited(self):
        from modules import credits as C
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        names = {n for n, *_ in C.COMPONENTS}
        with open(os.path.join(root, "requirements-build.txt"), encoding="utf-8") as f:
            for ln in f:
                pkg = ln.split("#")[0].split("==")[0].strip().lower()
                if pkg:
                    self.assertIn(C.PACKAGES.get(pkg), names, pkg)
        self.assertIn("Hamlib", names)
        self.assertIn('href="https://github.com/kgoba/ft8_lib/blob/master/LICENSE"', C.html())


class AboutTextTests(unittest.TestCase):
    def test_licences_and_disclaimer_in_four_languages(self):
        from hud import strings, strings_de, strings_fr
        from hud.settings_schema import build
        about = next(tb for tb in build() if tb.key == "about")
        self.assertEqual([s.extra for s in about.sections][-2:], ["licenses", "disclaimer"])   # helemaal onderaan
        src = {"de": strings_de, "fr": strings_fr}
        for lang in ("en", "nl", "de", "fr"):
            for key in ("lic.title", "lic.lead", "disc.title", "disc.text"):
                text = repr(vars(src[lang])) if lang in src else repr(vars(strings))
                self.assertIn(f"'{key}'", text, (lang, key))


class CatHamlibTests(unittest.TestCase):
    def _cfg(self, **kw):
        base = dict(cat_radio_type="Hamlib (300+ radios)", cat_hamlib_model=H.DUMMY,
                    cat_hamlib_name="Hamlib Dummy", cat_port="", cat_baud=0, cat_rigctld_path="",
                    cat_rtscts=False, cat_dtr=False, cat_rts=False)
        base.update(kw)
        return NS(**base)

    def test_kind_and_errors(self):
        from modules.cat_interface import CatInterface
        self.assertEqual(CatInterface(self._cfg())._kind(), "hamlib")
        self.assertEqual(CatInterface(self._cfg(cat_radio_type="Hamlib rigctld (TCP)"))._kind(), "rigctld")
        with mock.patch.object(H, "find_rigctld", return_value=""):
            ok, msg = CatInterface(self._cfg()).connect()
        self.assertFalse(ok)
        with mock.patch.object(H, "find_rigctld", return_value="rigctld"):
            ok, _ = CatInterface(self._cfg(cat_hamlib_model=0)).connect()
            self.assertFalse(ok)
            ok, _ = CatInterface(self._cfg(cat_hamlib_model=1028)).connect()   # geen poort
            self.assertFalse(ok)

    def test_dummy_radio_end_to_end(self):
        if not _rigctld():
            self.skipTest("rigctld not installed")
        from modules.cat_interface import CatInterface
        cat = CatInterface(self._cfg())
        ok, msg = cat.connect()
        self.assertTrue(ok, msg)
        try:
            rig = cat._rigctld
            self.assertTrue(rig.running)
            self.assertEqual(cat.set_freq_hz(7074000), (True, ""))
            self.assertEqual(cat._read_freq_hz_raw(), 7074000)
            self.assertTrue(cat.set_mode("USB")[0])
            self.assertIn("Hamlib Dummy", cat.identify()[1])
            self.assertIsNotNone(cat.read_meters()["s"])
        finally:
            cat.disconnect()
        self.assertFalse(rig.running)                                # HAMIOS stopt zijn eigen rigctld


if __name__ == "__main__":
    unittest.main()
