"""Geen vaste Windows-lettertypen in de code: op macOS kost dat ~0,5 s bij het opstarten (backlog M6)."""

import glob
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FontTests(unittest.TestCase):

    def test_no_fixed_windows_fonts(self):
        bad = []
        for p in glob.glob(os.path.join(ROOT, "hud", "*.py")) + \
                glob.glob(os.path.join(ROOT, "modules", "**", "*.py"), recursive=True):
            if os.path.basename(p) == "fonts.py":
                continue
            with open(p, encoding="utf-8") as f:
                if re.search(r"""["']Segoe UI["']|["' :]Consolas\b""", f.read()):
                    bad.append(os.path.relpath(p, ROOT))
        self.assertEqual(bad, [])

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_windows_is_unchanged(self):
        from modules import fonts
        self.assertEqual((fonts.UI, fonts.MONO), ("Segoe UI", "Consolas"))


if __name__ == "__main__":
    unittest.main()
