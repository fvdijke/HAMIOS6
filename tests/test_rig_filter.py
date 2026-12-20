"""CAT: the FT-950's receive filter (width, IF shift, notch, contour) as it lands in the decoder's audio."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from modules import cat_status as CS


def radio(**over):
    r = {"MD0;": "2", "IS0;": "+0000", "SH0;": "13", "NA0;": "0", "BP00;": "000", "BP01;": "100",
         "CO00;": "0000", "CO01;": "1800", "KP;": "08"}
    r.update(over)
    return lambda c: r.get(c)


class RigFilterTests(unittest.TestCase):

    def test_usb_width_and_shift(self):
        f = CS.read_yaesu_filter(radio(**{"IS0;": "+0100"}), "0310")
        self.assertEqual((f["mode"], f["width"], f["shift"]), ("USB", 2400, 100))
        self.assertEqual((f["lo"], f["hi"]), (400, 2800))
        self.assertIsNone(f["notch"])
        self.assertIsNone(f["contour"])

    def test_default_width_follows_narrow(self):
        self.assertEqual(CS.read_yaesu_filter(radio(**{"SH0;": "00"}), "0310")["width"], 2400)
        self.assertEqual(CS.read_yaesu_filter(radio(**{"SH0;": "00", "NA0;": "1"}), "0310")["width"], 1800)

    def test_cw_around_pitch(self):
        f = CS.read_yaesu_filter(radio(**{"MD0;": "3", "SH0;": "07"}), "0310")
        self.assertEqual((f["width"], f["pitch"]), (500, 700))
        self.assertEqual((f["lo"], f["hi"]), (450, 950))

    def test_notch_and_contour(self):
        f = CS.read_yaesu_filter(radio(**{"BP00;": "001", "CO00;": "0001"}), "0310")
        self.assertEqual((f["notch"], f["contour"]), (1000, 1800))

    def test_unknown_model_no_width_but_notch(self):
        f = CS.read_yaesu_filter(radio(**{"BP00;": "001"}), "9999")
        self.assertIsNone(f["width"])
        self.assertIsNone(f["lo"])
        self.assertEqual(f["notch"], 1000)

    def test_silent_radio(self):
        self.assertIsNone(CS.read_yaesu_filter(lambda c: None, "0310"))

    def test_waterfall_paints_filter(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from hud.digi_window import Waterfall
        w = Waterfall()
        w.resize(600, 160)
        w.set_rig(CS.read_yaesu_filter(radio(**{"BP00;": "001", "CO00;": "0001"}), "0310"))
        self.assertFalse(w.grab().isNull())
        w.set_rig(None)
        self.assertIsNone(w.rig)


if __name__ == "__main__":
    unittest.main()
