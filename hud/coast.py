"""
HAMIOS 6 — gedetailleerde kustlijnen en eilanden als vectoren.

De wereldkaart is een foto: een eiland van een paar km is kleiner dan één
kaartpixel en verdwijnt (zeker in de vlakke stijlen). Deze laag tekent de
landvlakken van Natural Earth (1:10 miljoen, publiek domein, ook kleine
eilanden) als vectoren:

  - scherp bij elke zoom; omtrek in schermpixels (niet dikker bij inzoomen);
  - in de vlakke stijlen gevuld met de landkleur; op foto-stijlen en bij
    "Alleen kustlijnen" alleen de omtrek;
  - een eiland kleiner dan een paar schermpixels wordt altijd een stipje
    (DXpedition-eilanden blijven vindbaar);
  - drie detailniveaus (vereenvoudigd vooraf): uitgezoomd weinig punten;
  - alleen wat in beeld is wordt getekend, en het resultaat blijft in een cache.

Eenmalige download (~3,6 MB) naar config/maps/coast_10m.npz.
"""

from __future__ import annotations

import io
import os
import urllib.request
import zipfile

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QThread, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsItem

from modules import mapview as _mv
from modules.version import USER_AGENT

from . import map_styles as MS

NE_URLS = {
    "land": "https://naciscdn.org/naturalearth/10m/physical/ne_10m_land.zip",
    "minor": "https://naciscdn.org/naturalearth/10m/physical/ne_10m_minor_islands.zip",
}
CACHE_VER = 1
LOD_TOL = (3.0, 0.75, 0.2, 0.0)      # vereenvoudiging in kaartpixels (4096 breed) per niveau
DOT_PX = 3.5                          # eiland kleiner dan dit (schermpixels): stipje
SMALL_PX = 12.0                       # tot deze maat (schermpixels): omtrek plus stip (atollen)
PREPARE_LEVELS = (0, 1, 2)            # vooraf in de laad-thread (hele kaart t/m 4K); 3 pas bij inzoomen

# Vulling (vlakke stijlen) en omtrek per kaartstijl
STYLE_COLORS = {
    "classic":  (QColor(45, 96, 128), QColor(150, 195, 220, 190)),
    "dark":     (QColor(38, 44, 52), QColor(120, 130, 145, 200)),
    "light":    (QColor(236, 226, 204), QColor(150, 135, 110, 220)),
    "contrast": (QColor(40, 40, 40), QColor(255, 255, 255, 230)),
    "satellite": (None, QColor(255, 255, 255, 170)),
    "night":    (None, QColor(170, 190, 220, 160)),
    "relief":   (None, QColor(255, 255, 255, 170)),
    "vector":   (None, QColor(150, 200, 225, 245)),   # alleen kustlijnen: geen vulling, alleen de lijn
}


def cache_path() -> str:
    return os.path.join(MS.MAPS_DIR, "coast_10m.npz")


# ── shapefile (polygonen) inlezen, zonder extra pakketten ─────────────────────
def parse_shp(data: bytes) -> list[np.ndarray]:
    """Alle ringen (lengte, breedte) uit een .shp met polygonen."""
    rings = []
    pos, n = 100, len(data)
    while pos + 8 <= n:
        rec_len = int.from_bytes(data[pos + 4:pos + 8], "big") * 2
        c = data[pos + 8:pos + 8 + rec_len]
        pos += 8 + rec_len
        if len(c) < 44 or int.from_bytes(c[0:4], "little") not in (5, 15, 25):
            continue
        nparts = int.from_bytes(c[36:40], "little")
        npts = int.from_bytes(c[40:44], "little")
        parts = np.frombuffer(c, "<i4", nparts, 44)
        pts = np.frombuffer(c, "<f8", npts * 2, 44 + 4 * nparts).reshape(-1, 2)
        bounds = list(parts) + [npts]
        for a, b in zip(bounds[:-1], bounds[1:]):
            if b - a >= 3:
                rings.append(pts[a:b])
    return rings


def to_scene(lonlat: np.ndarray) -> np.ndarray:
    x = (lonlat[:, 0] + 180.0) / 360.0 * _mv.MAP_W
    y = (90.0 - lonlat[:, 1]) / 180.0 * _mv.MAP_H
    return np.column_stack([x, y]).astype(np.float32)


def simplify(xy: np.ndarray, tol: float) -> np.ndarray:
    """Punten op een raster van tol kaartpixels; opeenvolgende dubbele weg."""
    if tol <= 0 or len(xy) < 4:
        return xy
    q = np.round(xy / tol)
    keep = np.ones(len(xy), dtype=bool)
    keep[1:] = np.any(q[1:] != q[:-1], axis=1)
    out = xy[keep]
    return out if len(out) >= 3 else xy[[0, len(xy) // 3, 2 * len(xy) // 3]]


def build_cache(zips: dict[str, bytes], path: str):
    rings = []
    for raw in zips.values():
        z = zipfile.ZipFile(io.BytesIO(raw))
        shp = next(n for n in z.namelist() if n.lower().endswith(".shp"))
        rings += parse_shp(z.read(shp))
    xy = [to_scene(r) for r in rings]
    offsets = np.cumsum([0] + [len(r) for r in xy]).astype(np.int64)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp.npz"
    np.savez_compressed(tmp, ver=np.array([CACHE_VER]), xy=np.concatenate(xy), offsets=offsets)
    os.replace(tmp, path)


def _poly_slow(xy: np.ndarray) -> QPolygonF:
    return QPolygonF([QPointF(float(x), float(y)) for x, y in xy])


def _poly_fast(xy: np.ndarray) -> QPolygonF:
    """Punten in één keer in het geheugen van de QPolygonF kopiëren (QPointF = twee
    doubles), i.p.v. per punt een QPointF maken: ~5–13× sneller."""
    import ctypes
    import shiboken6
    n = len(xy)
    poly = QPolygonF()
    poly.resize(n)
    addr = shiboken6.getCppPointer(poly.data())[0]
    dst = np.frombuffer((ctypes.c_double * (2 * n)).from_address(addr), dtype=np.float64)
    dst[:] = np.asarray(xy, dtype=np.float64).reshape(-1)
    return poly


def _pick_poly_builder():
    """Snelle weg alleen als die op dit systeem precies hetzelfde oplevert."""
    try:
        probe = np.array([[1.5, 2.25], [3.0, -4.5], [1e3, 7.0]], dtype=np.float32)
        if _poly_fast(probe) == _poly_slow(probe):
            return _poly_fast
    except Exception:
        pass
    return _poly_slow


_to_poly = None


def to_polygon(xy: np.ndarray) -> QPolygonF:
    global _to_poly
    if _to_poly is None:
        _to_poly = _pick_poly_builder()
    return _to_poly(xy)


def load_cache(path: str) -> list[np.ndarray] | None:
    try:
        d = np.load(path)
        if int(d["ver"][0]) != CACHE_VER:
            return None
        xy, off = d["xy"], d["offsets"]
        return [xy[off[i]:off[i + 1]] for i in range(len(off) - 1)]
    except Exception:
        return None


class Rings:
    """Ringen met omhullende; polygonen per detailniveau pas maken als ze in beeld
    komen (het grofste niveau vooraf), zodat laden snel blijft."""

    def __init__(self, rings: list[np.ndarray]):
        self.rings = rings
        self.boxes = []
        for r in rings:
            lo, hi = r.min(axis=0), r.max(axis=0)
            self.boxes.append(QRectF(float(lo[0]), float(lo[1]), float(hi[0] - lo[0]), float(hi[1] - lo[1])))
        self.mids = [b.center() for b in self.boxes]
        self._polys: list[dict] = [dict() for _ in LOD_TOL]

    def poly(self, level: int, i: int) -> QPolygonF | None:
        cache = self._polys[level]
        p = cache.get(i, False)
        if p is False:
            s = simplify(self.rings[i], LOD_TOL[level])
            p = to_polygon(s) if len(s) >= 3 else None
            cache[i] = p
        return p

    def prepare(self, level: int):
        for i in range(len(self.rings)):
            self.poly(level, i)


class CoastLoader(QThread):
    """Laadt de cache (of downloadt eerst eenmalig) en maakt de detailniveaus."""
    ready = Signal(object)            # Rings
    failed = Signal(str)
    downloading = Signal(int)         # bytes

    def run(self):
        try:
            path = cache_path()
            rings = load_cache(path) if os.path.exists(path) else None
            if rings is None:
                if os.environ.get("HAMIOS_OFFLINE") == "1":
                    raise RuntimeError("offline (tests)")
                zips, total = {}, 0
                for key, url in NE_URLS.items():
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=60) as r:
                        zips[key] = r.read()
                    total += len(zips[key])
                self.downloading.emit(total)
                build_cache(zips, path)
                rings = load_cache(path)
            if not rings:
                raise ValueError("geen kustlijnen")
            data = Rings(rings)
            # Wereldweergave meteen klaar: bij 'hele kaart' is niveau 1 (1080p) of 2 (4K)
            # nodig — anders bouwt de eerste tekenbeurt ze in de GUI-thread (~0,6 s)
            for level in PREPARE_LEVELS:
                data.prepare(level)
            self.ready.emit(data)
        except Exception as e:
            print(f"kustlijnen mislukt: {e}")
            self.failed.emit(str(e))


Z_DEFAULT = 0.7          # landvulling: boven basiskaart (0) en detailtegels (0.5), onder nacht/weer (0.75)
Z_ABOVE_NIGHT = 0.76     # lijnen en eilandstipjes: boven nacht, grijze lijn en weer, onder de rest


class _CoastLines(QGraphicsItem):
    """De lijnen en stipjes van CoastLayer, als eigen item boven nacht en weer.
    (Een kind-item kan niet boven lagen buiten de ouder uitkomen, vandaar los.)"""

    def __init__(self, owner: "CoastLayer"):
        super().__init__()
        self._owner = owner
        self.setZValue(Z_ABOVE_NIGHT)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemUsesExtendedStyleOption, True)
        self.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, _mv.MAP_W, _mv.MAP_H)

    def paint(self, painter: QPainter, option, widget=None):
        self._owner._paint(painter, option, fill=False)


class CoastLayer(QGraphicsItem):
    """Vector-kustlijnen en eilanden boven de basiskaart (en de detailtegels).
    De landvulling ligt onder nacht en weer; de lijnen (self.lines) erboven."""

    def __init__(self):
        super().__init__()
        self.setZValue(Z_DEFAULT)
        self.lines = _CoastLines(self)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemUsesExtendedStyleOption, True)
        self.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)
        self._lods = None
        self._style = "classic"
        self._pen = QPen()
        self._brush = None
        self._dot_pen = QPen()
        self.set_style("classic")

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, _mv.MAP_W, _mv.MAP_H)

    def set_data(self, lods):
        self._lods = lods
        self.update()
        self.lines.update()

    def itemChange(self, change, value):
        # de lijnen volgen scène en zichtbaarheid van de vulling
        if change == QGraphicsItem.GraphicsItemChange.ItemSceneHasChanged:
            if self.lines.scene() is not None and self.lines.scene() is not value:
                self.lines.scene().removeItem(self.lines)
            if value is not None and self.lines.scene() is None:
                value.addItem(self.lines)
        elif change == QGraphicsItem.GraphicsItemChange.ItemVisibleHasChanged:
            self.lines.setVisible(bool(value))
        return super().itemChange(change, value)

    @property
    def loaded(self) -> bool:
        return self._lods is not None

    def set_style(self, style: str):
        self._style = style
        fill, line = STYLE_COLORS.get(style, STYLE_COLORS["classic"])
        self._brush = QBrush(fill) if fill is not None else None
        self._pen = QPen(line, 1.0)
        self._pen.setCosmetic(True)                # schermpixels
        dot = QColor(line)
        dot.setAlpha(235)                          # stipjes goed zichtbaar, ook op foto-stijlen
        self._dot_pen = QPen(dot, DOT_PX)
        self._dot_pen.setCosmetic(True)
        self._dot_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        self.update()
        self.lines.update()

    def _level(self, device_scale: float) -> int:
        """Detailniveau: vereenvoudiging ≈ 0,7 schermpixel."""
        want = 0.7 / max(device_scale, 1e-6)
        for i, tol in enumerate(LOD_TOL):
            if tol <= want:
                return i
        return len(LOD_TOL) - 1

    def paint(self, painter: QPainter, option, widget=None):
        if self._brush is not None:                # alleen de vulling; lijnen in self.lines
            self._paint(painter, option, fill=True)

    def _paint(self, painter: QPainter, option, fill: bool):
        if not self._lods:
            return
        dpr = painter.device().devicePixelRatioF() if painter.device() else 1.0
        scale = painter.worldTransform().m11() * dpr
        data = self._lods
        level = self._level(scale)
        exposed = option.exposedRect if option is not None else self.boundingRect()
        min_box = DOT_PX / max(scale, 1e-6)
        small_box = SMALL_PX / max(scale, 1e-6)
        dots = []
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if fill:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._brush)
        else:
            painter.setPen(self._pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
        for i, box in enumerate(data.boxes):
            if not box.intersects(exposed):
                continue
            if box.width() < min_box and box.height() < min_box:
                dots.append(data.mids[i])          # te klein om te tekenen: stipje
                continue
            poly = data.poly(level, i)
            if poly is None or (box.width() < small_box and box.height() < small_box):
                dots.append(data.mids[i])          # klein (b.v. atol): ook een stip
            if poly is not None:
                painter.drawPolygon(poly)
        if dots and not fill:
            painter.setPen(self._dot_pen)
            painter.drawPoints(dots)
