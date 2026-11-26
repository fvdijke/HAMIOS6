"""
HAMIOS 6 — scherpere wereldkaart bij inzoomen (detailniveaus, zoals online kaarten).

De basiskaart is 4096 px breed: prima voor de hele wereld, maar bij ver inzoomen
wordt één kaartpixel een vlek. Daarom:

  - niveau 1 = 8192 px en niveau 2 = 16384 px breed, in tegels van 512 px,
    gemaakt uit de originelen op Wikimedia Commons (publiek domein):
      NASA Blue Marble 24000×12000 (20 MB) — classic, dark, light, contrast, satellite
      NASA Earth at night 13500×6750 (8 MB) — night
      SRTM-reliëf 21600×10800 (6 MB) + Blue Marble voor land/zee — relief
  - pas als je voor het eerst ver inzoomt: bron één keer downloaden en de tegels
    van de huidige stijl in de achtergrond maken (~15–30 s), in config/maps/detail/
  - DetailLayer (boven de basiskaart) tekent alleen de zichtbare tegels van het
    niveau dat bij de zoom past, laadt ze in de achtergrond en houdt er een
    beperkt aantal in het geheugen; nacht, grijze lijn, propagatie, D-RAP en
    aurora (in de basiskaart ingebakken) tekent hij er zelf overheen.
"""

from __future__ import annotations

import os
import shutil
import urllib.request
from collections import OrderedDict

from PySide6.QtCore import QObject, QRect, QRectF, QRunnable, QThread, QThreadPool, Qt, Signal
from PySide6.QtGui import QImage, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import QGraphicsItem

from modules import mapview as _mv
from modules.version import USER_AGENT

from . import map_styles as MS

TILE = 512
LEVELS = {1: 8192, 2: 16384}           # breedte van de kaart per niveau (hoogte = /2)
BUILD_VER = "1"                         # ophogen als het maken van tegels verandert

SOURCES = {
    "bluemarble": ("https://upload.wikimedia.org/wikipedia/commons/8/8f/"
                   "Whole_world_-_land_and_oceans_12000.jpg", 20_037_009),
    "night":      ("https://upload.wikimedia.org/wikipedia/commons/b/ba/The_earth_at_night.jpg", 7_813_537),
    "relief":     ("https://upload.wikimedia.org/wikipedia/commons/1/15/"
                   "Srtm_ramp2.world.21600x10800.jpg", 6_180_421),
}
STYLE_SOURCES = {"classic": ["bluemarble"], "dark": ["bluemarble"], "light": ["bluemarble"],
                 "contrast": ["bluemarble"], "satellite": ["bluemarble"],
                 "night": ["night"], "relief": ["bluemarble", "relief"]}


def detail_dir() -> str:
    return os.path.join(MS.MAPS_DIR, "detail")


def source_path(name: str) -> str:
    return os.path.join(detail_dir(), f"src_{name}.jpg")


def tile_path(style: str, level: int, x: int, y: int) -> str:
    return os.path.join(detail_dir(), style, str(level), f"{x}_{y}.jpg")


def _marker(style: str) -> str:
    return os.path.join(detail_dir(), style, "done.txt")


def tiles_ready(style: str) -> bool:
    try:
        with open(_marker(style), encoding="utf-8") as f:
            return f.read().strip() == BUILD_VER
    except OSError:
        return False


def download_size(style: str) -> int:
    """Nog te downloaden bytes voor deze stijl (0 = alles al aanwezig)."""
    return sum(SOURCES[n][1] for n in STYLE_SOURCES.get(style, []) if not os.path.exists(source_path(n)))


def level_for(device_scale: float) -> int:
    """Welk detailniveau bij deze zoom past (schermpixels per basiskaartpixel); 0 = basiskaart."""
    if device_scale <= 1.3:
        return 0
    return 1 if device_scale <= 2.6 else 2


def tiles_in(rect: QRectF, level: int) -> list[tuple[int, int]]:
    """Tegels (x, y) van een niveau die een stuk van de kaart (scènecoördinaten) raken."""
    f = LEVELS[level] / _mv.MAP_W
    nx, ny = LEVELS[level] // TILE, LEVELS[level] // 2 // TILE
    x0 = max(0, int(rect.left() * f // TILE))
    x1 = min(nx - 1, int(rect.right() * f // TILE))
    y0 = max(0, int(rect.top() * f // TILE))
    y1 = min(ny - 1, int(rect.bottom() * f // TILE))
    return [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]


def tile_rect(level: int, x: int, y: int) -> QRectF:
    """Waar een tegel op de kaart ligt (scènecoördinaten)."""
    s = TILE * _mv.MAP_W / LEVELS[level]
    return QRectF(x * s, y * s, s, s)


# ── tegels maken ──────────────────────────────────────────────────────────────
def _read_band(path: str, y0: int, y1: int, out_w: int, out_h: int) -> QImage:
    """Rijen y0..y1 (van de uitvoer, out_w×out_h) uit een groot bronbeeld, zonder het
    hele beeld in het geheugen te laden."""
    r = QImageReader(path)
    sw, sh = r.size().width(), r.size().height()
    sy0 = int(y0 * sh / out_h)
    sy1 = min(sh, max(sy0 + 1, int(round(y1 * sh / out_h))))
    r.setClipRect(QRect(0, sy0, sw, sy1 - sy0))
    img = r.read()
    if img.isNull():
        raise OSError(f"kon {os.path.basename(path)} niet lezen: {r.errorString()}")
    return img.scaled(out_w, y1 - y0, Qt.AspectRatioMode.IgnoreAspectRatio,
                      Qt.TransformationMode.SmoothTransformation)


def render_band(style: str, y0: int, y1: int, out_w: int, out_h: int) -> QImage:
    """Een horizontale strook van de detailkaart in de gekozen stijl."""
    if style == "night":
        return _read_band(source_path("night"), y0, y1, out_w, out_h)
    bm = _read_band(source_path("bluemarble"), y0, y1, out_w, out_h)
    rgb = MS.qimage_to_rgb(bm)
    if style == "relief":
        rel = _read_band(source_path("relief"), y0, y1, out_w, out_h).convertToFormat(
            QImage.Format.Format_Grayscale8)
        import numpy as np
        bpl = rel.bytesPerLine()
        gray = np.frombuffer(rel.constBits(), dtype=np.uint8,
                             count=bpl * rel.height()).reshape(rel.height(), bpl)[:, :rel.width()]
        return MS.rgb_to_qimage(MS.tint_relief(gray, MS.land_mask(rgb)))
    return MS.rgb_to_qimage(MS.recolor(rgb, style))


class DetailBuildThread(QThread):
    """Bron(nen) downloaden en de tegels van één stijl maken (eenmalig, achtergrond)."""
    progress = Signal(str, int)          # stijl, procent
    done = Signal(str, bool)             # stijl, gelukt

    def __init__(self, style: str, parent=None):
        super().__init__(parent)
        self.style = style
        self.abort = False

    def run(self):
        st = self.style
        try:
            os.makedirs(detail_dir(), exist_ok=True)
            names = STYLE_SOURCES[st]
            total = max(1, download_size(st))
            got = 0
            for n in names:                                     # 0–50 %: downloaden
                if os.path.exists(source_path(n)):
                    continue
                url, _size = SOURCES[n]
                tmp = source_path(n) + ".part"
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
                    while True:
                        if self.abort:
                            raise InterruptedError
                        chunk = r.read(256 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                        got += len(chunk)
                        self.progress.emit(st, min(50, int(50 * got / total)))
                if QImageReader(tmp).size().isEmpty():
                    raise ValueError(f"{n}: geen geldige afbeelding")
                os.replace(tmp, source_path(n))
            out = os.path.join(detail_dir(), st)
            shutil.rmtree(out, ignore_errors=True)
            w2, h2 = LEVELS[2], LEVELS[2] // 2
            band = 2 * TILE                                     # 2 tegelrijen niveau 2 = 1 rij niveau 1
            for i, y0 in enumerate(range(0, h2, band)):         # 50–100 %: tegels
                if self.abort:
                    raise InterruptedError
                strip = render_band(st, y0, min(h2, y0 + band), w2, h2)
                for ty in range(strip.height() // TILE):
                    for tx in range(w2 // TILE):
                        self._save(strip.copy(tx * TILE, ty * TILE, TILE, TILE),
                                   tile_path(st, 2, tx, y0 // TILE + ty))
                half = strip.scaled(w2 // 2, strip.height() // 2, Qt.AspectRatioMode.IgnoreAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
                for tx in range(half.width() // TILE):
                    self._save(half.copy(tx * TILE, 0, TILE, TILE), tile_path(st, 1, tx, y0 // band))
                self.progress.emit(st, 50 + int(50 * (i + 1) / (h2 // band)))
            with open(_marker(st), "w", encoding="utf-8") as f:
                f.write(BUILD_VER)
            self.done.emit(st, True)
        except InterruptedError:
            self.done.emit(st, False)
        except Exception as e:
            print(f"detailkaart {st} mislukt: {e}")
            self.done.emit(st, False)

    @staticmethod
    def _save(img: QImage, path: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not img.save(path, "JPG", 84):
            raise OSError(f"kon {path} niet opslaan")


# ── tekenen ───────────────────────────────────────────────────────────────────
class _Loaded(QObject):
    ready = Signal(object, QImage)       # sleutel, beeld


class _LoadTile(QRunnable):
    def __init__(self, key, path, sig):
        super().__init__()
        self.key, self.path, self.sig = key, path, sig

    def run(self):
        self.sig.ready.emit(self.key, QImage(self.path))


class DetailLayer(QGraphicsItem):
    """Scherpere tegels over de basiskaart, alleen waar en wanneer nodig."""

    CACHE = 72                             # tegels in het geheugen (~72 MB)
    need_build = None                      # callable(style) — gezet door de kaart

    def __init__(self, view):
        super().__init__()
        self._view = view
        self.style = ""
        self.enabled = True
        self._ready = False
        self._cache: OrderedDict = OrderedDict()
        self._pending: set = set()
        self._asked = False
        self._sig = _Loaded()
        self._sig.ready.connect(self._on_loaded)
        self._pool = QThreadPool()
        self._pool.setMaxThreadCount(2)
        self.setZValue(0.5)                # boven de basiskaart (0), onder nacht-items en lagen
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemUsesExtendedStyleOption, True)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, _mv.MAP_W, _mv.MAP_H)

    def set_style(self, style: str):
        if style == self.style:
            return
        self.style = style
        self._cache.clear()
        self._pending.clear()
        self._ready = tiles_ready(style)
        self._asked = False
        self.update()

    def tiles_built(self, style: str):
        if style == self.style:
            self._ready = True
            self._cache.clear()
            self.update()

    def set_enabled(self, on: bool):
        self.enabled = bool(on)
        self.update()

    def _on_loaded(self, key, img: QImage):
        self._pending.discard(key)
        if key[0] != self.style or img.isNull():
            return
        self._cache[key] = QPixmap.fromImage(img)
        while len(self._cache) > self.CACHE:
            self._cache.popitem(last=False)
        self.update(tile_rect(key[1], key[2], key[3]))

    def paint(self, painter: QPainter, option, widget=None):
        if not self.enabled or not self.style or self.style not in STYLE_SOURCES:
            return                                   # b.v. 'alleen kustlijnen': geen fototegels
        dpr = painter.device().devicePixelRatioF() if painter.device() else 1.0
        level = level_for(painter.worldTransform().m11() * dpr)
        if level == 0:
            return
        if not self._ready:
            if not self._asked and callable(self.need_build):
                self._asked = True                       # eenmalig per stijl
                self.need_build(self.style)
            return
        exposed = option.exposedRect if option is not None else self.boundingRect()
        drawn = []
        for x, y in tiles_in(exposed, level):
            key = (self.style, level, x, y)
            pm = self._cache.get(key)
            if pm is None:
                lower = self._cache.get((self.style, 1, x // 2, y // 2)) if level == 2 else None
                if lower is not None:                    # tijdelijk het grovere niveau
                    r = tile_rect(level, x, y)
                    src = QRectF((x % 2) * TILE / 2, (y % 2) * TILE / 2, TILE / 2, TILE / 2)
                    painter.drawPixmap(r, lower, src)
                    drawn.append(r)
                if key not in self._pending:
                    self._pending.add(key)
                    self._pool.start(_LoadTile(key, tile_path(*key), self._sig))
                continue
            self._cache.move_to_end(key)
            r = tile_rect(level, x, y)
            painter.drawPixmap(r, pm, QRectF(pm.rect()))
            drawn.append(r)
        if drawn:
            self._overlays(painter, drawn)

    def _overlays(self, painter: QPainter, rects: list[QRectF]):
        """De in de basiskaart ingebakken lagen, in dezelfde volgorde, over de tegels."""
        v = self._view
        imgs = [it._image for it, on in ((v._night, v._night.isVisible()), (v._grayline, v._grayline.isVisible()),
                                         (v._propmap, v._propmap.isVisible()), (v._drap, v._drap.isVisible()))
                if on and getattr(it, "_image", None) is not None]
        if v._aurora.isVisible():
            aur = v._aurora.ovation_image()
            if aur is not None:
                imgs.append(aur)
        if not imgs:
            return
        # Eén keer per laag over het hele getekende gebied (geknipt op de tegels),
        # i.p.v. per tegel: 5 lagen × tientallen tegels werd honderden drawImage's per beeld.
        from PySide6.QtGui import QPainterPath
        clip = QPainterPath()
        area = QRectF()
        for r in rects:
            clip.addRect(r)
            area = area.united(r)
        painter.save()
        painter.setClipPath(clip, Qt.ClipOperation.IntersectClip)
        for img in imgs:
            sx, sy = img.width() / _mv.MAP_W, img.height() / _mv.MAP_H
            painter.drawImage(area, img, QRectF(area.x() * sx, area.y() * sy, area.width() * sx, area.height() * sy))
        painter.restore()

    def shutdown(self):
        self._pool.clear()
        self._pool.waitForDone(2000)

