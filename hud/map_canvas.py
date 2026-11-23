"""
HAMIOS 6 — de wereldkaart: de v5-MapView (alle lagen, pannen, zoomen, klikken)
met wisselbare kaartstijlen.

Alleen het laden van de basisafbeelding is anders dan in v5: in plaats van
altijd de blauwe v5-kleuren maakt StyledMapView de gekozen stijl, met een
cache per stijl (config/maps/style_<naam>.png). Wisselen gaat zonder herstart.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QImage, QPixmap, QColor

from modules import mapview as _mv

from . import map_styles as MS


def _source_file() -> str | None:
    for p in (_mv._HIRES_FILE, _mv.MAP_FILE):
        if os.path.exists(p):
            return p
    return None


def _cache_file(style: str) -> str:
    return os.path.join(MS.MAPS_DIR, f"style_{style}.png")


def _cache_key(src: str, style: str) -> str:
    st = os.stat(src)
    extra = ""
    if style in MS.DOWNLOADS and os.path.exists(MS.download_path(style)):
        extra = f":{int(os.stat(MS.download_path(style)).st_mtime)}"
    return f"v6r2:{style}:{os.path.basename(src)}:{st.st_size}:{int(st.st_mtime)}{extra}"


class StyledMapView(_mv.MapView):
    style_changed     = Signal(str)            # stijl staat op de kaart
    download_progress = Signal(str, int, int)  # stijl, ontvangen, totaal
    download_failed   = Signal(str)

    _style = "classic"                         # gelezen in super().__init__

    def __init__(self, style: str = "classic", parent=None):
        StyledMapView._style = style if style in MS.STYLES else "classic"
        self._style_thread = None
        self._dl_thread = None
        self._hover_info = True
        super().__init__(parent)
        self.viewport().installEventFilter(self)

    # ── kaart vult altijd het hele venster (geen lege band boven/onder) ────────
    def fitInView(self, rect, mode=None):
        """v5 past de kaart in (2:1, lege band op een breed scherm); de HUD vult het
        venster: de kaart is achtergrond van elk scherm. Aan de randen valt een
        klein stukje weg."""
        from PySide6.QtCore import QRectF
        if QRectF(rect) == QRectF(0, 0, _mv.MAP_W, _mv.MAP_H):
            mode = Qt.AspectRatioMode.KeepAspectRatioByExpanding
        super().fitInView(rect, mode if mode is not None else Qt.AspectRatioMode.KeepAspectRatio)

    def _fit_scale(self) -> float:
        vw = self.viewport().width() or 1
        vh = self.viewport().height() or 1
        return max(vw / _mv.MAP_W, vh / _mv.MAP_H)

    # ── muis-over-info (Instellingen → Kaart) ─────────────────────────────────
    def set_hover_info(self, on: bool):
        """Aan: locator (laag Maidenhead) en landprefix (laag Callsign) onder de muis."""
        self._hover_info = bool(on)
        if not on:
            self._clear_hover()

    def _update_hover(self, vp_pos):
        if not self._hover_info:
            return
        super()._update_hover(vp_pos)

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if obj is self.viewport() and ev.type() == QEvent.Type.ToolTip:
            # Geen losse tooltips op de kaart (zon, maan, spots, paden): alleen de
            # locator- en landprefix-info, en die alleen als die laag aan staat
            return True
        return super().eventFilter(obj, ev)

    @property
    def style(self) -> str:
        return self._style

    def set_style(self, style: str):
        if style not in MS.STYLES or style == self._style:
            return
        self._style = style
        self._load_base_map()

    # ── vervangt MapView._load_base_map ───────────────────────────────────────
    def _load_base_map(self):
        src = _source_file()
        if not src:
            pix = QPixmap(_mv.MAP_W, _mv.MAP_H)
            pix.fill(QColor(27, 58, 92))
            self._set_base(pix)
            return
        style = self._style
        if style in MS.DOWNLOADS and not os.path.exists(MS.download_path(style)):
            self._start_download(style)
            return                                  # huidige kaart blijft staan
        key = _cache_key(src, style)
        cached = QImage(_cache_file(style))
        if not cached.isNull() and cached.text("hamios6") == key \
                and cached.width() == _mv.MAP_W:
            self._set_base(QPixmap.fromImage(cached))
            self.style_changed.emit(style)
            return
        base = QImage(src)
        if self._base_src is None:                  # eerste start: meteen iets tonen
            self._set_base(QPixmap.fromImage(base.scaled(
                _mv.MAP_W, _mv.MAP_H, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation)))
        t = MS.StyleRenderThread(style, base, _mv.MAP_W, _mv.MAP_H)
        t.done.connect(lambda s, img, k=key: self._on_style_rendered(s, img, k))
        t.finished.connect(t.deleteLater)
        t.finished.connect(lambda th=t: self._threads.discard(th))
        self._threads.add(t)
        t.start()

    def _on_style_rendered(self, style: str, img: QImage, key: str):
        if img.isNull() or style != self._style:
            return                                   # inmiddels andere stijl gekozen
        try:
            os.makedirs(MS.MAPS_DIR, exist_ok=True)
            img.setText("hamios6", key)
            tmp = _cache_file(style) + ".tmp"
            if img.save(tmp, "PNG"):
                os.replace(tmp, _cache_file(style))
        except OSError:
            pass
        self._set_base(QPixmap.fromImage(img))
        self.style_changed.emit(style)

    def _start_download(self, style: str):
        if self._dl_thread is not None:
            return
        t = MS.MapDownloadThread(style)
        t.progress.connect(self.download_progress)
        t.done.connect(self._on_downloaded)
        t.finished.connect(t.deleteLater)
        t.finished.connect(lambda th=t: (self._threads.discard(th), setattr(self, "_dl_thread", None)))
        self._threads.add(t)
        self._dl_thread = t
        t.start()

    def _on_downloaded(self, style: str, ok: bool):
        if not ok:
            self.download_failed.emit(style)
            return
        if style == self._style:
            self._load_base_map()
