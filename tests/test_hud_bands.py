"""Tests voor hud/bands.py (frequentie → band, band omhoog/omlaag)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hud.bands import BandStack, band_of, default_freq, format_freq


class BandTests(unittest.TestCase):

    def test_band_of(self):
        self.assertEqual(band_of(28_074_000), "10m")
        self.assertEqual(band_of(14_000_000), "20m")
        self.assertEqual(band_of(7_300_000), "40m")
        self.assertEqual(band_of(9_420_000), "")      # omroepband
        self.assertEqual(band_of(0), "")
        self.assertEqual(band_of(None), "")

    def test_format_freq(self):
        self.assertEqual(format_freq(28_074_000), ("28.074", ".000"))
        self.assertEqual(format_freq(7_074_250), ("7.074", ".250"))
        self.assertEqual(format_freq(0), ("—", ""))

    def test_step_uses_default_then_memory(self):
        st = BandStack()
        self.assertEqual(st.step(28_074_000, -1), default_freq("12m"))
        self.assertEqual(st.step(14_074_000, +1), default_freq("17m"))
        st.remember(24_940_000)
        self.assertEqual(st.step(28_074_000, -1), 24_940_000)

    def test_step_at_edges_and_outside_bands(self):
        st = BandStack()
        self.assertEqual(st.step(1_840_000, -1), default_freq("160m"))
        self.assertEqual(st.step(432_174_000, +1), default_freq("70cm"))
        self.assertEqual(st.step(9_420_000, +1), default_freq("30m"))   # tussen 40 en 30 m
        self.assertEqual(st.step(9_420_000, -1), default_freq("40m"))


if __name__ == "__main__":
    unittest.main()
