"""HAMIOS — kleine getekende plaatjes (vinkjes, pijltjes) voor QSS: één keer tekenen, daarna hergebruiken.

De bestandsnaam bevat een controlegetal van alles wat het uiterlijk bepaalt. Bestaat het bestand
al, dan is er bij het starten niets te tekenen of te schrijven.
"""

from __future__ import annotations

import os
import zlib

DRAW_VERSION = 1            # ophogen als de tekencode zelf verandert


def cached_png(folder: str, name: str, look: tuple, draw) -> str:
    """Pad (met /) van het plaatje; draw() geeft het QImage als het er nog niet is."""
    crc = zlib.crc32(repr((DRAW_VERSION, look)).encode())
    path = os.path.join(folder, f"{name}_{crc:08x}.png")
    try:
        ready = os.path.getsize(path) > 0
    except OSError:
        ready = False
    if not ready:
        tmp = f"{path}.{os.getpid()}.tmp"
        try:
            if draw().save(tmp, "PNG"):
                os.replace(tmp, path)
        except OSError:
            pass
    return path.replace("\\", "/")
