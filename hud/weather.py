"""
HAMIOS 6 — weerlagen op de wereldkaart: bewolking en neerslag.

  Bewolking — NOAA GMGSI (Global Mosaic of Geostationary Satellite Imagery):
              infrarood van alle weersatellieten (GOES, Meteosat, Himawari …),
              wereldwijd tot ~72° N/Z, dag en nacht, ~5 min oud. Komt via de WMS
              van NOAA nowCOAST direct in onze projectie (lengte/breedte).
  Neerslag  — RainViewer-radarmosaic: waar weerradars staan (Europa, Noord-Amerika,
              Australië, Japan …), ~10 min oud. Tegels in Web Mercator, hier
              omgerekend naar onze projectie.

Beide gratis en zonder sleutel; bron vermeld in de Help. De beelden worden in een
thread opgehaald en omgezet (numpy) en als doorzichtige laag boven de kaart gelegd.
"""

from __future__ import annotations

import json
import math
import urllib.request

import numpy as np
from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QGraphicsItem, QGraphicsPixmapItem

from modules import mapview as _mv
from modules.version import USER_AGENT

CLOUDS_URL = ("https://nowcoast.noaa.gov/geoserver/satellite/wms?service=WMS&version=1.3.0&request=GetMap"
              "&layers=global_longwave_imagery_mosaic&styles=&crs=EPSG:4326&bbox=-90,-180,90,180"
              "&width={w}&height={h}&format=image/png&transparent=true")
RAINVIEWER_INDEX = "https://api.rainviewer.com/public/weather-maps.json"
RADAR_ZOOM = 3                       # 8×8 tegels van 256 px = 2048 px wereld
RADAR_COLOR = 2                      # RainViewer-kleurschema 'Universal Blue'
OUT_W, OUT_H = 2048, 1024            # laag: 2048×1024 (lengte/breedte), opgerekt tot de kaart
REFRESH_MIN = 10


def _get(url: str, timeout: float = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _qimage_rgba(img: QImage) -> np.ndarray:
    img = img.convertToFormat(QImage.Format.Format_RGBA8888)
    h, w, bpl = img.height(), img.width(), img.bytesPerLine()
    buf = np.frombuffer(img.constBits(), dtype=np.uint8, count=bpl * h).reshape(h, bpl)
    return buf[:, :w * 4].reshape(h, w, 4).copy()


def _rgba_qimage(a: np.ndarray) -> QImage:
    a = np.ascontiguousarray(a)
    h, w, _ = a.shape
    return QImage(a.data, w, h, 4 * w, QImage.Format.Format_RGBA8888).copy()


# ── bewolking ─────────────────────────────────────────────────────────────────
def clouds_overlay(gray: np.ndarray, valid: np.ndarray | None = None) -> np.ndarray:
    """Infrarood (0..255, koud = licht) → wit met doorzichtigheid: heldere lucht en
    warm land weg, hoge koude wolken het duidelijkst. Geen gegevens (buiten de
    satellieten, rond de polen: doorzichtig of zwart in de bron) → weg."""
    g = gray.astype(np.float32)
    alpha = np.clip((g - 105.0) / 120.0, 0.0, 1.0) ** 1.2 * 210.0
    alpha[g < 8] = 0
    if valid is not None:
        v = valid & np.roll(valid, 2, axis=0) & np.roll(valid, -2, axis=0)   # rafelrand weg
        alpha[~v] = 0
    out = np.empty(gray.shape + (4,), dtype=np.uint8)
    shade = (215 + np.clip(g - 150, 0, 105) * 0.38).astype(np.uint8)   # hoge toppen witter
    out[..., 0] = shade
    out[..., 1] = shade
    out[..., 2] = np.minimum(255, shade.astype(np.int16) + 8).astype(np.uint8)
    out[..., 3] = alpha.astype(np.uint8)
    return out


def fetch_clouds() -> QImage:
    img = QImage.fromData(_get(CLOUDS_URL.format(w=OUT_W, h=OUT_H)))
    if img.isNull():
        raise ValueError("bewolking: geen afbeelding")
    rgba = _qimage_rgba(img)
    gray = rgba[..., :3].mean(axis=2)
    return _rgba_qimage(clouds_overlay(gray, rgba[..., 3] > 200))


# ── neerslag ──────────────────────────────────────────────────────────────────
def mercator_rows(out_h: int, merc_h: int) -> tuple[np.ndarray, np.ndarray]:
    """Voor elke uitvoerrij (breedte +90 … −90): de rij in het Mercator-beeld en of
    die bestaat (Mercator stopt bij ±85,05°)."""
    lat = 90.0 - (np.arange(out_h) + 0.5) * 180.0 / out_h
    ok = np.abs(lat) < 85.0511
    phi = np.radians(np.clip(lat, -85.0511, 85.0511))
    y = (1.0 - np.log(np.tan(phi) + 1.0 / np.cos(phi)) / math.pi) / 2.0 * merc_h
    return np.clip(y.astype(np.int64), 0, merc_h - 1), ok


def mercator_to_equirect(merc: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
    """Web-Mercator-wereldbeeld (RGBA) → lengte/breedte-beeld."""
    mh, mw = merc.shape[:2]
    rows, ok = mercator_rows(out_h, mh)
    cols = np.clip(((np.arange(out_w) + 0.5) * mw / out_w).astype(np.int64), 0, mw - 1)
    out = merc[rows][:, cols]
    out[~ok] = 0
    return out


def fetch_radar() -> tuple[QImage, int]:
    """(neerslaglaag, tijdstip unix) van de nieuwste RainViewer-radarmosaic."""
    idx = json.loads(_get(RAINVIEWER_INDEX, 20))
    frame = idx["radar"]["past"][-1]
    base = idx["host"] + frame["path"]
    n = 2 ** RADAR_ZOOM
    merc = np.zeros((256 * n, 256 * n, 4), dtype=np.uint8)
    for ty in range(n):
        for tx in range(n):
            data = _get(f"{base}/256/{RADAR_ZOOM}/{tx}/{ty}/{RADAR_COLOR}/1_1.png", 20)
            tile = QImage.fromData(data)
            if tile.isNull():
                continue
            merc[ty * 256:(ty + 1) * 256, tx * 256:(tx + 1) * 256] = _qimage_rgba(
                tile.scaled(256, 256, Qt.AspectRatioMode.IgnoreAspectRatio))
    return _rgba_qimage(mercator_to_equirect(merc, OUT_W, OUT_H)), int(frame["time"])


class WeatherFetch(QThread):
    """Haalt de gevraagde lagen op; done(soort, beeld, tijd) per laag."""
    done = Signal(str, QImage, int)
    failed = Signal(str, str)

    def __init__(self, kinds: list[str], parent=None):
        super().__init__(parent)
        self.kinds = list(kinds)

    def run(self):
        import time
        for kind in self.kinds:
            try:
                if kind == "clouds":
                    self.done.emit(kind, fetch_clouds(), int(time.time()))
                else:
                    img, ts = fetch_radar()
                    self.done.emit(kind, img, ts)
            except Exception as e:
                print(f"weerlaag {kind} mislukt: {e}")
                self.failed.emit(kind, str(e))


class WeatherItem(QGraphicsPixmapItem):
    """Eén weerlaag (bewolking of neerslag), ingebakken in de basiskaart direct boven
    de kaartfoto en ónder nacht, grijze lijn, propagatie, D-RAP en aurora — zodat de
    grijze lijn en de nacht over de wolken vallen (MapView._compose_base, en over de
    detailtegels: map_detail.DetailLayer._overlays). Het item tekent zelf niets."""

    def __init__(self, z: float):
        super().__init__()
        self.stamp = 0
        self._image: QImage | None = None
        self._on_change = None                     # vóór setVisible (die roept itemChange aan)
        self.setZValue(z)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemHasNoContents, True)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setVisible(False)

    def has_image(self) -> bool:
        return self._image is not None and not self._image.isNull()

    def set_image(self, img: QImage, stamp: int = 0):
        self._image = img
        self.setScale(_mv.MAP_W / max(1, img.width()))
        self.stamp = stamp
        if self._on_change:
            self._on_change()

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemVisibleHasChanged and self._on_change:
            self._on_change()
        return super().itemChange(change, value)

