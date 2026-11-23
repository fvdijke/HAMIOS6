"""EXE-start: meegeleverde bestanden komen één keer naast de EXE, nooit overschreven."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import HAMIOS6


class SeedTests(unittest.TestCase):

    def test_copies_missing_and_keeps_existing(self):
        with tempfile.TemporaryDirectory() as bundle, tempfile.TemporaryDirectory() as app:
            os.makedirs(os.path.join(bundle, "config"))
            for rel in ("worldmap_eq.jpg", "hamios.ico",
                        os.path.join("config", "hamios_resources.json")):
                with open(os.path.join(bundle, rel), "w") as f:
                    f.write("bundled")
            with open(os.path.join(app, "hamios.ico"), "w") as f:
                f.write("mine")
            done = HAMIOS6.seed_bundled_files(app, bundle)
            self.assertIn("worldmap_eq.jpg", done)
            self.assertNotIn("hamios.ico", done)
            with open(os.path.join(app, "hamios.ico")) as f:
                self.assertEqual(f.read(), "mine")
            self.assertTrue(os.path.exists(os.path.join(app, "config", "hamios_resources.json")))
            self.assertEqual(HAMIOS6.seed_bundled_files(app, bundle), [])

    def test_script_run_does_nothing(self):
        with tempfile.TemporaryDirectory() as app:
            self.assertEqual(HAMIOS6.seed_bundled_files(app, None if not hasattr(sys, "_MEIPASS") else app), [])


if __name__ == "__main__":
    unittest.main()
