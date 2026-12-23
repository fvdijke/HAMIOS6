"""
HAMIOS 6 — kaartstijlen voor de wereldkaart.

Alle stijlen gebruiken dezelfde lagen; alleen de onderste afbeelding wisselt.

  Ingebouwd (uit worldmap_eq.jpg, geen download):
    classic   — HAMIOS 5: donkerblauwe zee, blauw land (zelfde kleuren als v5)
    dark      — bijna zwarte zee, donkergrijs land
    contrast  — zwarte zee, donker land met witte kustlijn (High readability)
    satellite — de NASA Blue Marble-foto zelf

  Downloaden bij eerste gebruik (Wikimedia Commons, publiek domein):
    night     — NASA Earth Observatory "The earth at night"
    relief    — NASA SRTM-reliëf (Reto Stöckli), land getint, zee uit de basiskaart

De rekenfuncties zijn pure numpy, los te testen; de Qt-threads staan onderaan.
"""

from __future__ import annotations

import os
import urllib.request

import numpy as np
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QImage

from modules._appdir import APP_DIR
from modules.version import USER_AGENT

STYLES = ["classic", "dark", "contrast", "satellite", "night", "relief", "vector"]
BUILT_IN = {"classic", "dark", "contrast", "satellite", "vector"}
# 'vector' = alleen kustlijnen: effen achtergrond, alleen de omtrek van land en eilanden (hud/coast.py), geen vulling
VECTOR_SEA = (16, 30, 46)
DOWNLOADS = {
    "night":  "https://upload.wikimedia.org/wikipedia/commons/thumb/b/ba/"
              "The_earth_at_night.jpg/3840px-The_earth_at_night.jpg",
    "relief": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/15/"
              "Srtm_ramp2.world.21600x10800.jpg/3840px-Srtm_ramp2.world.21600x10800.jpg",
}

# (zee, land) in RGB
PALETTES = {
    "classic":  ((27, 58, 92), (45, 96, 128)),      # = v5 _MapColorizeThread
    "dark":     ((8, 10, 14), (38, 44, 52)),
    "contrast": ((0, 0, 0), (40, 40, 40)),
}

# Hoe licht de kaart gemiddeld is: bepaalt de dekking van de glaspanelen
GLASS_ALPHA = {"classic": 200, "dark": 180, "contrast": 205,
               "satellite": 195, "night": 180, "relief": 215, "vector": 190}

MAPS_DIR = os.path.join(APP_DIR, "config", "maps")


def resolve(style: str) -> str:
    """A style that exists (a removed one from an older version, like 'light', becomes classic)."""
    return style if style in STYLES else "classic"


def download_path(style: str) -> str:
    return os.path.join(MAPS_DIR, f"{style}.jpg")


def is_available(style: str) -> bool:
    return style in BUILT_IN or os.path.exists(download_path(style))


# ── numpy-kern ────────────────────────────────────────────────────────────────
def land_mask(rgb: np.ndarray) -> np.ndarray:
    """True = land. Zelfde regel als v5: water is duidelijk blauwer dan rood en groen."""
    r = rgb[..., 0].astype(np.int16)
    g = rgb[..., 1].astype(np.int16)
    b = rgb[..., 2].astype(np.int16)
    water = (b > r + 15) & (b > g)
    return ~water


def coastline(mask: np.ndarray) -> np.ndarray:
    """1 px rand waar land en zee elkaar raken."""
    m = mask
    edge = np.zeros_like(m)
    edge[1:, :] |= m[1:, :] != m[:-1, :]
    edge[:, 1:] |= m[:, 1:] != m[:, :-1]
    return edge


def recolor(rgb: np.ndarray, style: str) -> np.ndarray:
    """Nieuwe RGB-array voor een ingebouwde tweekleurige stijl."""
    if style == "satellite":
        return rgb.copy()
    ocean, land = PALETTES[style]
    mask = land_mask(rgb)
    out = np.empty_like(rgb)
    out[...] = ocean
    out[mask] = land
    if style == "contrast":
        out[coastline(mask)] = (255, 255, 255)
    return out


def tint_relief(gray: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Reliëf (0..255 grijs) op het land, met een warme tint; de zee egaal blauwgrijs."""
    g = gray.astype(np.float32) / 255.0
    out = np.empty(gray.shape + (3,), dtype=np.uint8)
    land = np.stack([60 + 150 * g, 70 + 140 * g, 55 + 110 * g], axis=-1)
    out[...] = (22, 40, 58)
    out[mask] = land[mask].astype(np.uint8)
    return out


# ── Qt-koppeling ─────────────────────────────────────────────────────────────
def qimage_to_rgb(img: QImage) -> np.ndarray:
    img = img.convertToFormat(QImage.Format.Format_RGB888)
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    buf = np.frombuffer(img.constBits(), dtype=np.uint8, count=bpl * h).reshape(h, bpl)
    return buf[:, : w * 3].reshape(h, w, 3).copy()


def rgb_to_qimage(rgb: np.ndarray) -> QImage:
    rgb = np.ascontiguousarray(rgb)
    h, w, _ = rgb.shape
    return QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()


def render_style(style: str, base: QImage, out_w: int, out_h: int) -> QImage:
    """Maak de kaartafbeelding voor een stijl (blokkerend — draai in een thread)."""
    if style == "vector":                        # alleen kustlijnen: effen zee, land komt uit de vectorlaag
        from PySide6.QtGui import QColor
        out = QImage(out_w, out_h, QImage.Format.Format_RGB32)
        out.fill(QColor(*VECTOR_SEA))
        return out
    # zo scherp als de bron toelaat (de 3840-px kaart), maximaal de uitvoer; vroeger 2048 px
    ww = max(2048, min(base.width(), out_w))
    work = base.scaled(ww, ww // 2, Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)
    rgb = qimage_to_rgb(work)
    if style in PALETTES or style == "satellite":
        out = rgb_to_qimage(recolor(rgb, style))
    elif style == "night":
        out = QImage(download_path("night"))
    elif style == "relief":
        rel = QImage(download_path("relief")).convertToFormat(QImage.Format.Format_Grayscale8)
        rel = rel.scaled(work.width(), work.height(), Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
        bpl = rel.bytesPerLine()
        gray = np.frombuffer(rel.constBits(), dtype=np.uint8,
                             count=bpl * rel.height()).reshape(rel.height(), bpl)[:, :rel.width()]
        out = rgb_to_qimage(tint_relief(gray, land_mask(rgb)))
    else:
        out = base
    if out.isNull():
        out = base
    return out.scaled(out_w, out_h, Qt.AspectRatioMode.IgnoreAspectRatio,
                      Qt.TransformationMode.SmoothTransformation)


def preview(style: str, w: int = 176, h: int = 88) -> QImage:
    """Klein voorbeeldplaatje van een stijl (voor de instellingen), direct uit
    de wereldkaart of de gedownloade kaart; leeg als er niets is."""
    src = os.path.join(APP_DIR, "worldmap_eq.jpg")
    if style in DOWNLOADS:
        if not os.path.exists(download_path(style)):
            return QImage()
        if style == "night":
            return QImage(download_path("night")).scaled(
                w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    if not os.path.exists(src):
        return QImage()
    base = QImage(src)
    return render_style(style, base, w, h) if style != "satellite" else base.scaled(
        w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


class StyleRenderThread(QThread):
    done = Signal(str, QImage)

    def __init__(self, style: str, base: QImage, out_w: int, out_h: int, cache_file: str = "",
                 cache_key: str = "", parent=None):
        super().__init__(parent)
        self._args = (style, base, out_w, out_h)
        self._cache = (cache_file, cache_key)

    def _save(self, img: QImage):
        """In de kaartcache zetten: hier in de thread, zodat het scherm niet stilstaat."""
        path, key = self._cache
        if not path or img.isNull():
            return
        try:
            os.makedirs(MAPS_DIR, exist_ok=True)
            img.setText("hamios6", key)
            tmp = f"{path}.{id(self):x}.tmp"            # kaart en decoderkaart kunnen tegelijk bezig zijn
            if img.save(tmp, "PNG"):
                os.replace(tmp, path)
        except OSError:
            pass

    def run(self):
        style = self._args[0]
        try:
            img = render_style(*self._args)
        except Exception as e:      # pragma: no cover - corrupte download e.d.
            print(f"kaartstijl {style} mislukt: {e}")
            img = QImage()
        self._save(img)
        self.done.emit(style, img)


class MapDownloadThread(QThread):
    progress = Signal(str, int, int)     # stijl, ontvangen, totaal
    done     = Signal(str, bool)         # stijl, gelukt

    def __init__(self, style: str, parent=None):
        super().__init__(parent)
        self._style = style

    def run(self):
        url, dest = DOWNLOADS[self._style], download_path(self._style)
        os.makedirs(MAPS_DIR, exist_ok=True)
        tmp = dest + ".part"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as r, open(tmp, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                got = 0
                while True:
                    chunk = r.read(64 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    self.progress.emit(self._style, got, total)
            if QImage(tmp).isNull():
                raise ValueError("geen geldige afbeelding")
            os.replace(tmp, dest)
            self.done.emit(self._style, True)
        except Exception as e:
            print(f"download {self._style} mislukt: {e}")
            try:
                os.remove(tmp)
            except OSError:
                pass
            self.done.emit(self._style, False)
