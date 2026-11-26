"""
HAMIOS 6 — de wereldkaart: de v5-MapView (alle lagen, pannen, zoomen, klikken)
met wisselbare kaartstijlen.

Alleen het laden van de basisafbeelding is anders dan in v5: in plaats van
altijd de blauwe v5-kleuren maakt StyledMapView de gekozen stijl, met een
cache per stijl (config/maps/style_<naam>.png). Wisselen gaat zonder herstart.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QRectF, QTimer, Signal, Qt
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
    detail_started    = Signal(str, int)       # stijl, te downloaden bytes
    detail_progress   = Signal(str, int)       # stijl, procent
    detail_done       = Signal(str, bool)      # stijl, gelukt

    _style = "classic"                         # gelezen in super().__init__

    def __init__(self, style: str = "classic", parent=None):
        StyledMapView._style = style if style in MS.STYLES else "classic"
        self._style_thread = None
        self._dl_thread = None
        self._hover_info = True
        self._detail = None
        super().__init__(parent)
        self.viewport().installEventFilter(self)
        from PySide6.QtWidgets import QGraphicsView
        # Alleen de echt gewijzigde stukjes hertekenen (b.v. een paar inslagen), niet het
        # omhullende rechthoek van alles: gemeten ~40 % minder processortijd in rust.
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate)
        from .map_detail import DetailLayer
        self._detail = DetailLayer(self)           # scherpere tegels bij inzoomen
        self._detail.need_build = self._build_detail
        self.scene().addItem(self._detail)
        self._detail.set_style(self._style)
        self._detail_thread = None
        self._detail_next = None
        self._detail_on = True
        from .coast import CoastLayer
        self._coast = CoastLayer()                 # vector-kustlijnen en eilanden
        self.scene().addItem(self._coast)
        self._coast.set_style(self._style)
        self._coast.setVisible(False)
        self._coast_loader = None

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

    # ── vlot pannen en zoomen: momentopname verschuiven ───────────────────────
    # Alle lagen tekenen kost met veel lagen ~100 ms per beeld (10 beelden/s).
    # Tijdens pannen/zoomen wordt daarom een momentopname van het beeld verschoven
    # en geschaald (de basiskaart eronder voor de randen); ~0,2 s na de laatste
    # beweging tekent de kaart weer alles scherp. De momentopname wordt bij het begin
    # van een beweging gemaakt (één gewoon beeld, ~50 ms) — in rust kost het niets.

    def _ensure_snapshot(self):
        if getattr(self, "_snap_busy", False):          # grab() kan zelf een resize/scroll geven
            return
        if getattr(self, "_interacting", False) or not self.isVisible():
            return
        if not getattr(self, "_snap_dirty", True) and getattr(self, "_snap", None) is not None:
            return
        vp = self.viewport()
        if vp.width() < 10:
            return
        self._snap_busy = True
        try:
            self._snap = vp.grab()
        finally:
            self._snap_busy = False
        self._snap_rect = self.viewportTransform().inverted()[0].mapRect(QRectF(vp.rect()))
        self._snap_dirty = False

    def _begin_interaction(self):
        if getattr(self, "_snap_busy", False):
            return                                  # scroll door de momentopname zelf: geen interactie
        if not getattr(self, "_interacting", False):
            if getattr(self, "_snap", None) is None or getattr(self, "_snap_dirty", True):
                self._ensure_snapshot()             # geen verse: nu (één keer) maken
            self._snap_live = getattr(self, "_snap", None) is not None
        super()._begin_interaction()

    def _end_interaction(self):
        self._snap_live = False
        self._snap_dirty = True
        super()._end_interaction()

    def paintEvent(self, ev):
        if self._compose_pending():
            self._compose_base()                    # nooit een beeld zonder de net gewijzigde lagen
        snap = getattr(self, "_snap", None)
        if not (getattr(self, "_snap_live", False) and snap is not None) or getattr(self, "_snap_busy", False):
            super().paintEvent(ev)
            if not getattr(self, "_snap_busy", False):
                self._snap_dirty = True             # beeld veranderd: bij de volgende beweging nieuw
            return
        from PySide6.QtCore import QRectF as _R
        from PySide6.QtGui import QPainter as _P
        vp = self.viewport()
        p = _P(vp)
        p.fillRect(vp.rect(), self.backgroundBrush())
        vt = self.viewportTransform()
        base = self._base_map.pixmap()
        if not base.isNull():                         # randen buiten de momentopname: kale kaart
            vis = vt.inverted()[0].mapRect(_R(vp.rect())).intersected(_R(0, 0, _mv.MAP_W, _mv.MAP_H))
            if not vis.isEmpty():
                k = base.width() / _mv.MAP_W
                p.drawPixmap(vt.mapRect(vis), base, _R(vis.x() * k, vis.y() * k, vis.width() * k, vis.height() * k))
        p.drawPixmap(vt.mapRect(self._snap_rect), snap, _R(snap.rect()))
        p.end()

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
        if self._detail is not None:
            self._detail.set_style(style)
        if getattr(self, "_coast", None) is not None:
            self._coast.set_style(style)
            self.set_coast_visible(getattr(self, "_coast_wanted", False))   # 'alleen kustlijnen': altijd aan

    # ── kustlijnen en eilanden (vectoren) ─────────────────────────────────────
    def set_coast_visible(self, on: bool):
        self._coast_wanted = bool(on)
        on = bool(on) or self._style == "vector"     # zonder foto is de vectorlaag de kaart
        self._coast.setVisible(on)
        if on and not self._coast.loaded and self._coast_loader is None:
            from .coast import CoastLoader
            t = CoastLoader()
            t.ready.connect(self._coast.set_data)
            t.finished.connect(t.deleteLater)
            t.finished.connect(lambda th=t: (self._threads.discard(th), setattr(self, "_coast_loader", None)))
            self._threads.add(t)
            self._coast_loader = t
            t.start()

    # ── detailkaart (scherper bij inzoomen) ───────────────────────────────────
    def set_detail_enabled(self, on: bool):
        self._detail_on = bool(on)
        if self._detail is not None:
            self._detail.set_enabled(on)

    def _compose_base(self):
        super()._compose_base()
        if getattr(self, "_detail", None) is not None:
            self._detail.update()                   # ingebakken lagen ook over de tegels

    def _build_detail(self, style: str):
        """Eerste keer ver ingezoomd in deze stijl: bron downloaden en tegels maken."""
        if not self._detail_on:
            return
        from . import map_detail as MD
        if self._detail_thread is not None:
            if self._detail_thread.style != style:
                self._detail_next = style            # na de huidige
            return
        t = MD.DetailBuildThread(style)
        t.progress.connect(self.detail_progress)
        t.done.connect(self._on_detail_done)
        t.finished.connect(t.deleteLater)
        t.finished.connect(lambda th=t: (self._threads.discard(th), setattr(self, "_detail_thread", None),
                                         self._start_next_detail()))
        self._threads.add(t)
        self._detail_thread = t
        self.detail_started.emit(style, MD.download_size(style))
        t.start()

    def _on_detail_done(self, style: str, ok: bool):
        if ok and self._detail is not None:
            self._detail.tiles_built(style)
        self.detail_done.emit(style, ok)

    def _start_next_detail(self):
        nxt, self._detail_next = self._detail_next, None
        if nxt and nxt == self._style:
            from . import map_detail as MD
            if not MD.tiles_ready(nxt):
                self._build_detail(nxt)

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
