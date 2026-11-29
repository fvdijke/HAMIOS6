"""
HAMIOS 6 — kleine verschillen tussen Windows, macOS en Linux op één plek.

Op Windows geeft alles hier precies terug wat HAMIOS altijd al gebruikte, zodat
de Windows-versie niet verandert.
"""

from __future__ import annotations

import os
import sys

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


def shortcut_hint(key: str, platform: str | None = None) -> str:
    """Tekst voor een Ctrl-sneltoets: 'Ctrl K', op macOS '⌘K' (Qt maakt van Ctrl daar ⌘)."""
    plat = platform or sys.platform
    return f"⌘{key}" if plat == "darwin" else f"Ctrl {key}"


def serial_example(n: int = 3, platform: str | None = None) -> str:
    """Voorbeeld van een seriële poort voor dit systeem (placeholder in Instellingen)."""
    plat = platform or sys.platform
    if plat == "darwin":
        return "/dev/cu.usbserial-…"
    if plat.startswith("linux"):
        return "/dev/ttyUSB0"
    return f"COM{n}"


def antenna_designer_path(base: str, platform: str | None = None) -> str | None:
    """Pad naar de HAM Antenna Designer voor dit systeem, of None als die er (nog) niet is."""
    plat = platform or sys.platform
    name = "HAM_Antenna_Designer.exe" if plat == "win32" else "HAM_Antenna_Designer"
    path = os.path.join(base, "tools", name)
    if plat == "win32":
        return path                      # Windows: zoals altijd (foutmelding als hij ontbreekt)
    return path if os.path.isfile(path) else None

