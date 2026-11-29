"""
HAMIOS 6 — alle tests draaien, veilig.

Zet HAMIOS6_HOME op een tijdelijke map vóórdat er ook maar één module wordt
geladen: config, caches en kaarten komen dan daar terecht, nooit in de echte
config-map. De wereldkaart wordt gekopieerd zodat de kaart-tests hem vinden.

    py -3.14 run_tests.py            (alle tests)
    py -3.14 run_tests.py -k bands   (alleen tests met 'bands' in de naam)
"""

import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    home = tempfile.mkdtemp(prefix="hamios6-test-")
    os.environ["HAMIOS6_HOME"] = home
    os.environ["HAMIOS_OFFLINE"] = "1"      # tests downloaden niets (kustlijnen e.d.)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("HAMIOS_UPDATE_CHECK", "0")
    src = os.path.join(ROOT, "worldmap_eq.jpg")
    if os.path.exists(src):
        shutil.copy2(src, os.path.join(home, "worldmap_eq.jpg"))
    sys.path.insert(0, ROOT)
    argv = [sys.argv[0], "discover", "-s", os.path.join(ROOT, "tests")] + sys.argv[1:]
    prog = unittest.main(module=None, argv=argv, exit=False)
    shutil.rmtree(home, ignore_errors=True)
    return 0 if prog.result.wasSuccessful() else 1


if __name__ == "__main__":
    code = main()
    # Net als HAMIOS6.finish(): direct stoppen, zonder de opruimronde van PySide
    # (die crasht soms bij het afbreken van nog levende Qt-objecten na de tests).
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
