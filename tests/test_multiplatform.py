"""Multiplatform (fase 2): macOS/Linux-gedrag, en Windows blijft precies zoals het was."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

from hud import osinfo
from modules import _appdir, sound

_app = QApplication.instance() or QApplication([])


class AppDirTests(unittest.TestCase):

    def test_user_data_dir_macos(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home}):
            p = _appdir._user_data_dir("darwin", {})
            self.assertEqual(p, os.path.join(home, "Library", "Application Support", "HAMIOS6"))
            self.assertTrue(os.path.isdir(p))

    def test_user_data_dir_linux_default_and_xdg(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home}):
            self.assertEqual(_appdir._user_data_dir("linux", {}),
                             os.path.join(home, ".local", "share", "HAMIOS6"))
            xdg = os.path.join(home, "xdg")
            self.assertEqual(_appdir._user_data_dir("linux", {"XDG_DATA_HOME": xdg}),
                             os.path.join(xdg, "HAMIOS6"))

    def _frozen_app_dir(self, platform, exe_dir, home):
        env = {k: v for k, v in os.environ.items() if k != "HAMIOS6_HOME"}
        env["HOME"] = home
        env["USERPROFILE"] = home                 # Windows: expanduser gebruikt USERPROFILE
        with mock.patch.dict(os.environ, env, clear=True), \
             mock.patch.object(sys, "frozen", True, create=True), \
             mock.patch.object(sys, "platform", platform), \
             mock.patch.object(sys, "executable", os.path.join(exe_dir, "HAMIOS6")):
            return _appdir._get_app_dir()

    def test_frozen_mac_never_next_to_app(self):
        with tempfile.TemporaryDirectory() as exe_dir, tempfile.TemporaryDirectory() as home:
            got = self._frozen_app_dir("darwin", exe_dir, home)
            self.assertEqual(got, os.path.join(home, "Library", "Application Support", "HAMIOS6"))

    def test_frozen_windows_unchanged_next_to_exe(self):
        with tempfile.TemporaryDirectory() as exe_dir, tempfile.TemporaryDirectory() as home:
            self.assertEqual(self._frozen_app_dir("win32", exe_dir, home), exe_dir)


class SoundTests(unittest.TestCase):

    def test_non_windows_uses_system_player(self):
        with mock.patch.object(sys, "platform", "darwin"), \
             mock.patch.object(sound, "_play_external") as ext:
            sound.play_sat_enter()
            sound.play_sat_ping()
        self.assertEqual(ext.call_count, 2)
        self.assertEqual(len(ext.call_args_list[1].args), 2)       # ping = twee tonen

    def test_windows_does_not_use_system_player(self):
        with mock.patch.object(sys, "platform", "win32"), \
             mock.patch.object(sound, "_play_external") as ext:
            sound.play_beep(1000, 50)
        ext.assert_not_called()

    def test_find_player(self):
        with mock.patch("shutil.which", side_effect=lambda c: "/usr/bin/" + c if c == "aplay" else None):
            self.assertEqual(sound._find_player("linux"), ["aplay", "-q"])
        with mock.patch("shutil.which", return_value=None):
            self.assertIsNone(sound._find_player("darwin"))

    def test_wav_file_reused(self):
        wav = sound._tone_wav(700, 30)
        a, b = sound._wav_file(wav), sound._wav_file(wav)
        self.assertEqual(a, b)
        with open(a, "rb") as f:
            self.assertEqual(f.read(), wav)


class OsInfoTests(unittest.TestCase):

    def test_shortcut_hint(self):
        self.assertEqual(osinfo.shortcut_hint("K", "win32"), "Ctrl K")
        self.assertEqual(osinfo.shortcut_hint("K", "linux"), "Ctrl K")
        self.assertEqual(osinfo.shortcut_hint("K", "darwin"), "⌘K")

    def test_serial_example(self):
        self.assertEqual(osinfo.serial_example(3, "win32"), "COM3")
        self.assertEqual(osinfo.serial_example(5, "win32"), "COM5")
        self.assertEqual(osinfo.serial_example(3, "linux"), "/dev/ttyUSB0")
        self.assertTrue(osinfo.serial_example(3, "darwin").startswith("/dev/cu."))

    def test_antenna_designer(self):
        with tempfile.TemporaryDirectory() as base:
            self.assertTrue(osinfo.antenna_designer_path(base, "win32").endswith(".exe"))
            self.assertIsNone(osinfo.antenna_designer_path(base, "darwin"))
            os.makedirs(os.path.join(base, "tools"))
            exe = os.path.join(base, "tools", "HAM_Antenna_Designer")
            open(exe, "w").close()
            self.assertEqual(osinfo.antenna_designer_path(base, "linux"), exe)


class BootSplashTests(unittest.TestCase):
    """pyi_splash alleen gebruiken als de Windows-EXE het plaatje echt toont (M16)."""

    def test_only_with_running_bootloader_splash(self):
        import HAMIOS6 as H
        env = {k: v for k, v in os.environ.items() if k != "_PYI_SPLASH_IPC"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertFalse(H._boot_splash_running())                  # bron: nooit
            with mock.patch.object(sys, "frozen", True, create=True):
                self.assertFalse(H._boot_splash_running())              # mac/Linux-build: geen plaatje
                with mock.patch.dict(os.environ, {"_PYI_SPLASH_IPC": "1"}):
                    self.assertTrue(H._boot_splash_running())           # Windows-EXE met plaatje


class MacCheckLayoutTests(unittest.TestCase):

    def test_only_on_macos(self):
        self.assertFalse(osinfo.fix_mac_check_layout(_app, "win32"))
        self.assertFalse(osinfo.fix_mac_check_layout(_app, "linux"))

    @unittest.skipUnless(sys.platform == "darwin", "alleen macOS")
    def test_checkboxes_in_grid_do_not_overlap(self):
        from PySide6.QtWidgets import QCheckBox, QGridLayout, QWidget
        from hud.checks import CHECK_QSS
        self.assertTrue(osinfo.fix_mac_check_layout(_app))
        w = QWidget()
        w.setStyleSheet(CHECK_QSS)
        g = QGridLayout(w)
        g.setVerticalSpacing(2)
        cbs = [QCheckBox(f"laag {i}") for i in range(4)]
        for i, cb in enumerate(cbs):
            g.addWidget(cb, i, 0)
        w.adjustSize()
        w.show()
        _app.processEvents()
        pitch = cbs[1].y() - cbs[0].y()
        self.assertGreaterEqual(pitch, cbs[0].height())     # geen overlap
        w.close()


if __name__ == "__main__":
    unittest.main()
