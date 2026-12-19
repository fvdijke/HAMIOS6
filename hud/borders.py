"""
HAMIOS 6 — country borders as vectors, for every map (main map and decoder map).

Natural Earth admin-0 land boundaries (1:10 million, public domain), drawn as thin lines in
screen pixels, sharp at every zoom; three levels of detail; only what is in view is drawn.
Line colour follows the map style. One download (~0.5 MB) to config/maps/borders_10m.npz,
shared by every map in the app.
"""

from __future__ import annotations

import io
import os
import urllib.request
import zipfile

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QThread, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsItem

from modules import mapview as _mv
from modules.version import USER_AGENT

from . import map_styles as MS
from .coast import to_scene

URL = "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_boundary_lines_land.zip"
CACHE_VER = 1
LOD_TOL = (3.0, 0.75, 0.2, 0.0)
Z = 0.765                       # above the coast lines (0.76), under spots and labels

STYLE_COLORS = {
    "classic":  QColor(235, 240, 245, 150),
    "dark":     QColor(180, 190, 205, 150),
    "light":    QColor(120, 100, 80, 190),
    "contrast": QColor(255, 255, 255, 200),
    "satellite": QColor(255, 255, 255, 160),
    "night":    QColor(200, 210, 230, 140),
    "relief":   QColor(255, 255, 255, 160),
    "vector":   QColor(150, 200, 225, 170),
}

_shared = {"lines": None, "loader": None, "waiting": []}


def cache_path() -> str:
    return os.path.join(MS.MAPS_DIR, "borders_10m.npz")


def parse_lines(data: bytes) -> list[np.ndarray]:
    """Every part (lon, lat) of a .shp with polylines (or polygons)."""
    out = []
    pos, n = 100, len(data)
    while pos + 8 <= n:
        rec_len = int.from_bytes(data[pos + 4:pos + 8], "big") * 2
        c = data[pos + 8:pos + 8 + rec_len]
        pos += 8 + rec_len
        if len(c) < 44 or int.from_bytes(c[0:4], "little") not in (3, 13, 23, 5, 15, 25):
            continue
        nparts = int.from_bytes(c[36:40], "little")
        npts = int.from_bytes(c[40:44], "little")
        parts = np.frombuffer(c, "<i4", nparts, 44)
        pts = np.frombuffer(c, "<f8", npts * 2, 44 + 4 * nparts).reshape(-1, 2)
        bounds = list(parts) + [npts]
        for a, b in zip(bounds[:-1], bounds[1:]):
            if b - a >= 2:
                out.append(pts[a:b])
    return out


def simplify(xy: np.ndarray, tol: float) -> np.ndarray:
    if tol <= 0 or len(xy) < 3:
        return xy
    q = np.round(xy / tol)
    keep = np.ones(len(xy), dtype=bool)
    keep[1:] = np.any(q[1:] != q[:-1], axis=1)
    keep[-1] = True                                   # a line keeps both ends
    out = xy[keep]
    return out if len(out) >= 2 else xy[[0, -1]]


def build_cache(raw: bytes, path: str):
    z = zipfile.ZipFile(io.BytesIO(raw))
    shp = next(n for n in z.namelist() if n.lower().endswith(".shp"))
    lines = [to_scene(p) for p in parse_lines(z.read(shp))]
    offsets = np.cumsum([0] + [len(r) for r in lines]).astype(np.int64)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp.npz"
    np.savez_compressed(tmp, ver=np.array([CACHE_VER]), xy=np.concatenate(lines), offsets=offsets)
    os.replace(tmp, path)


def load_cache(path: str) -> list[np.ndarray] | None:
    try:
        d = np.load(path)
        if int(d["ver"][0]) != CACHE_VER:
            return None
        xy, off = d["xy"], d["offsets"]
        return [xy[off[i]:off[i + 1]] for i in range(len(off) - 1)]
    except Exception:
        return None


class Lines:
    """Polylines with their boxes; polygons per level of detail made when first in view."""

    def __init__(self, lines: list[np.ndarray]):
        self.lines = lines
        self.boxes = []
        for r in lines:
            lo, hi = r.min(axis=0), r.max(axis=0)
            self.boxes.append(QRectF(float(lo[0]), float(lo[1]), max(0.01, float(hi[0] - lo[0])),
                                     max(0.01, float(hi[1] - lo[1]))))
        self._polys: list[dict] = [dict() for _ in LOD_TOL]

    def poly(self, level: int, i: int) -> QPolygonF:
        cache = self._polys[level]
        p = cache.get(i)
        if p is None:
            s = simplify(self.lines[i], LOD_TOL[level])
            p = QPolygonF([QPointF(float(x), float(y)) for x, y in s])
            cache[i] = p
        return p

    def prepare(self, level: int):
        for i in range(len(self.lines)):
            self.poly(level, i)


class BorderLoader(QThread):
    ready = Signal(object)            # Lines
    failed = Signal(str)

    def run(self):
        try:
            path = cache_path()
            lines = load_cache(path) if os.path.exists(path) else None
            if lines is None:
                if os.environ.get("HAMIOS_OFFLINE") == "1":
                    raise RuntimeError("offline (tests)")
                req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=60) as r:
                    raw = r.read()
                build_cache(raw, path)
                lines = load_cache(path)
            if not lines:
                raise ValueError("no borders")
            data = Lines(lines)
            data.prepare(0)
            data.prepare(1)
            self.ready.emit(data)
        except Exception as e:
            print(f"grenzen mislukt: {e}")
            self.failed.emit(str(e))


def request(callback):
    """callback(Lines) once the borders are there; one load for every map."""
    if _shared["lines"] is not None:
        callback(_shared["lines"])
        return
    _shared["waiting"].append(callback)
    if _shared["loader"] is None:
        t = BorderLoader()

        def done(data):
            _shared["lines"] = data
            for cb in _shared["waiting"]:
                try:
                    cb(data)
                except RuntimeError:                    # that map is gone
                    pass
            _shared["waiting"].clear()

        t.ready.connect(done)
        t.finished.connect(lambda: _shared.update(loader=None))
        t.finished.connect(t.deleteLater)
        _mv._layers.keep_thread_alive(t)
        _shared["loader"] = t
        t.start()


class BorderLayer(QGraphicsItem):
    def __init__(self):
        super().__init__()
        self.setZValue(Z)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemUsesExtendedStyleOption, True)
        self.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)
        self._data: Lines | None = None
        self._pen = QPen()
        self.set_style("classic")
        self.setVisible(False)

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, _mv.MAP_W, _mv.MAP_H)

    @property
    def loaded(self) -> bool:
        return self._data is not None

    def set_data(self, data):
        self._data = data
        self.update()

    def show_borders(self, on: bool):
        """Visible or not; loads the data the first time."""
        self.setVisible(bool(on))
        if on and self._data is None:
            request(self.set_data)

    def set_style(self, style: str):
        self._pen = QPen(STYLE_COLORS.get(style, STYLE_COLORS["classic"]), 0.9)
        self._pen.setCosmetic(True)
        self.update()

    def _level(self, scale: float) -> int:
        want = 0.7 / max(scale, 1e-6)
        for i, tol in enumerate(LOD_TOL):
            if tol <= want:
                return i
        return len(LOD_TOL) - 1

    def paint(self, painter: QPainter, option, widget=None):
        if self._data is None:
            return
        dpr = painter.device().devicePixelRatioF() if painter.device() else 1.0
        scale = painter.worldTransform().m11() * dpr
        level = self._level(scale)
        exposed = option.exposedRect if option is not None else self.boundingRect()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(self._pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        d = self._data
        for i, box in enumerate(d.boxes):
            if box.intersects(exposed):
                painter.drawPolyline(d.poly(level, i))
