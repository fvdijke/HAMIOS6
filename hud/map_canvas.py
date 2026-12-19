"""
HAMIOS 6 — de wereldkaart: de v5-MapView (alle lagen, pannen, zoomen, klikken)
met wisselbare kaartstijlen.

Alleen het laden van de basisafbeelding is anders dan in v5: in plaats van
altijd de blauwe v5-kleuren maakt StyledMapView de gekozen stijl, met een
cache per stijl (config/maps/style_<naam>.png). Wisselen gaat zonder herstart.
"""

from __future__ import annotations

import os

import time

from PySide6.QtCore import QRectF, QTimer, Signal, Qt
from PySide6.QtGui import QImage, QPixmap, QColor, QRegion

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
    draws_rings = True                         # bliksemringen: zie ring_update
    RING_FRAME_MAX_AGE = 2.0                   # s: beeldbuffer hooguit zo oud (vangnet)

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
        from .borders import BorderLayer
        self._borders = BorderLayer()              # landsgrenzen (vectoren, gedeeld met de decoderkaart)
        self.scene().addItem(self._borders)
        self._borders.set_style(self._style)
        self._ring_region = QRegion()              # gebied dat alleen voor de ringen opnieuw moet
        self._frame = None                         # kaart zonder ringen (beeldbuffer)
        self._frame_key = None
        self._frame_time = 0.0
        self._frame_grabbing = False
        # Satellieticonen tekent de kaart zelf, net als de ringen: boven de beeldbuffer,
        # zodat ze 4× per seconde vloeiend kunnen schuiven zonder de kaart te hertekenen
        self._sat_layer.external_icons = True
        self._sat_layer._icons.setVisible(False)

    # ── kaart: altijd de volle 360° in de breedte ─────────────────────────────
    # 6.0.17: de kaart past in de breedte, zodat je altijd de hele wereld ziet en
    # footprints, banen en raketsporen bij de datumgrens kloppen. Tot 6.0.16 vulde de
    # kaart het hele venster en viel er bij een venster dat niet 2:1 is links en rechts
    # een stuk weg (b.v. ~25° bij 1,86:1, ~72° op een 16:10-scherm). Wat boven en onder
    # overblijft, vult drawBackground met de uitgerekte boven- en onderrand van de kaart.
    def fitInView(self, rect, mode=None):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QTransform
        if QRectF(rect) == QRectF(0, 0, _mv.MAP_W, _mv.MAP_H):
            s = self._fit_scale()
            self.setTransform(QTransform.fromScale(s, s))
            self.centerOn(_mv.MAP_W / 2, _mv.MAP_H / 2)
            return
        super().fitInView(rect, mode if mode is not None else Qt.AspectRatioMode.KeepAspectRatio)

    def _fit_scale(self) -> float:
        vw = self.viewport().width() or 1
        return vw / _mv.MAP_W

    def drawBackground(self, painter, rect):
        """Stroken boven en onder de kaart: de bovenste en onderste pixelrij van de kaart
        (foto + nacht, grijze lijn, weer) uitgerekt, zodat de kaart er naadloos in
        doorloopt, ook in het nachtgedeelte."""
        super().drawBackground(painter, rect)
        if rect.top() >= 0 and rect.bottom() <= _mv.MAP_H:
            return
        layers = [self._base_map.pixmap()]
        baked = getattr(self, "_baked", None)
        if baked is not None and baked.isVisible():
            layers.append(baked.pixmap())
        W, H = _mv.MAP_W, _mv.MAP_H
        for pm in layers:
            if pm is None or pm.isNull():
                continue
            pw, ph = pm.width(), pm.height()
            if rect.top() < 0:
                painter.drawPixmap(QRectF(0, rect.top(), W, -rect.top()), pm, QRectF(0, 0, pw, 1))
            if rect.bottom() > H:
                painter.drawPixmap(QRectF(0, H, W, rect.bottom() - H), pm, QRectF(0, ph - 1, pw, 1))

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

    # ── laagcaches: genoeg ruimte voor de schermgrootte ───────────────────────
    # Elke gecachte laag (kaart, raster, landcodes, satellieten, PSK, kust, bliksem …)
    # bewaart een beeld zo groot als de kaart op het scherm. Past dat niet in Qt's
    # pixmapcache (standaard 128 MB), dan gooit Qt bij elk beeld caches weg en tekent
    # ze opnieuw: op een groot of geschaald scherm haperde zo de animatie zodra er
    # één laag bij kwam (b.v. landcodes). Gemeten op 4K: 24 → 7 ms per beeld.
    CACHED_LAYERS = 14

    def _fit_pixmap_cache(self):
        from PySide6.QtGui import QPixmapCache
        vp = self.viewport()
        dpr = vp.devicePixelRatioF() or 1.0
        need_kb = int(vp.width() * dpr * vp.height() * dpr * 4 * self.CACHED_LAYERS / 1024)
        if need_kb > QPixmapCache.cacheLimit():
            QPixmapCache.setCacheLimit(need_kb)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit_pixmap_cache()

    def showEvent(self, ev):
        super().showEvent(ev)
        self._fit_pixmap_cache()                    # ook bij een ander scherm (andere schaal)

    # ── bliksemringen: vloeiend via een beeldbuffer ───────────────────────────
    # Een ringbeeld (25 per seconde) liet Qt alle kaartlagen onder de ringen opnieuw
    # samenstellen (~20 ms processortijd per beeld). Nu wordt de kaart zonder ringen
    # bewaard; een beeld waarin alleen ringen veranderen zet dat stukje terug en tekent
    # de ringen erop (~1 ms). Verandert er iets anders, dan tekent de kaart gewoon en
    # wordt de buffer vóór het volgende ringbeeld vernieuwd.

    def _view_key(self):
        vp = self.viewport()
        t = self.viewportTransform()
        return (vp.width(), vp.height(), vp.devicePixelRatioF(),
                round(t.m11(), 9), round(t.m22(), 9), round(t.dx(), 3), round(t.dy(), 3))

    def _frame_ok(self) -> bool:
        return (self._frame is not None and self._frame_key == self._view_key()
                and time.monotonic() - self._frame_time < self.RING_FRAME_MAX_AGE)

    def _drop_frame(self):
        if self._frame is not None and time.monotonic() - self._frame_time < 0.25:
            # Kaart verandert zelf voortdurend (b.v. bewegende DX-lijnen): even geen
            # buffer, anders wordt hij elk beeld opnieuw gemaakt (dubbel werk)
            self._no_frame_until = time.monotonic() + 1.0
        self._frame = None

    def ring_update(self, scene_rects):
        """Door de bliksemlaag aangeroepen per animatieframe (scènecoördinaten)."""
        vp = self.viewport()
        if not self.isVisible() or vp.width() < 10:
            return
        if (not self._frame_ok() and not getattr(self, "_interacting", False)
                and time.monotonic() >= getattr(self, "_no_frame_until", 0.0)):
            self._frame_grabbing = True              # buffer: kaart zonder ringen
            try:
                self._frame = vp.grab()
            finally:
                self._frame_grabbing = False
            self._frame_key = self._view_key()
            self._frame_time = time.monotonic()
        vt = self.viewportTransform()
        for r in scene_rects:
            vr = vt.mapRect(r).toAlignedRect().adjusted(-2, -2, 2, 2)
            self._ring_region += vr
            vp.update(vr)

    def _paint_rings(self, painter):
        """Boven de kaart (of de beeldbuffer): bliksemringen en satellieticonen."""
        lay = getattr(self, "_lightning", None)
        if lay is not None and lay.isVisible() and lay._rings.isVisible():
            painter.setTransform(self.viewportTransform())
            lay._rings.paint_rings(painter)
        sl = getattr(self, "_sat_layer", None)
        if sl is not None and sl.isVisible() and getattr(sl, "external_icons", False):
            painter.setTransform(self.viewportTransform())
            sl.paint_icons(painter, cached=True)       # footprints uit een eigen beeld (goedkoop)

    def paintEvent(self, ev):
        if self._compose_pending():
            self._compose_base()                    # nooit een beeld zonder de net gewijzigde lagen
        if self._frame_grabbing:                    # buffer maken: alleen de kaart
            super().paintEvent(ev)
            return
        ring_only = (not self._ring_region.isEmpty()
                     and ev.region().subtracted(self._ring_region).isEmpty())
        self._ring_region = QRegion()
        snap = getattr(self, "_snap", None)
        live_snap = getattr(self, "_snap_live", False) and snap is not None and not getattr(self, "_snap_busy", False)
        if ring_only and not live_snap and self._frame_ok():
            from PySide6.QtGui import QPainter as _P
            p = _P(self.viewport())
            p.drawPixmap(0, 0, self._frame)          # geknipt tot het ringgebied
            self._paint_rings(p)
            p.end()
            return
        if not live_snap:
            super().paintEvent(ev)
            if not getattr(self, "_snap_busy", False):
                self._snap_dirty = True             # beeld veranderd: bij de volgende beweging nieuw
            self._drop_frame()                      # kaart veranderd: buffer opnieuw maken
            from PySide6.QtGui import QPainter as _P
            p = _P(self.viewport())
            self._paint_rings(p)
            p.end()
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
        if obj is self.viewport() and ev.type() in (QEvent.Type.MouseMove, QEvent.Type.Leave):
            self._frame = None                      # muis-over-info verandert kleine stukjes kaart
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
        if getattr(self, "_borders", None) is not None:
            self._borders.set_style(style)
        if getattr(self, "_coast", None) is not None:
            self._coast.set_style(style)
            self.set_coast_visible(getattr(self, "_coast_wanted", False))   # 'alleen kustlijnen': altijd aan

    def set_borders_visible(self, on: bool):
        self._borders.show_borders(on)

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
            _mv._layers.keep_thread_alive(t)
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
        _mv._layers.keep_thread_alive(t)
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
        _mv._layers.keep_thread_alive(t)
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
        _mv._layers.keep_thread_alive(t)
        self._dl_thread = t
        t.start()

    def _on_downloaded(self, style: str, ok: bool):
        if not ok:
            self.download_failed.emit(style)
            return
        if style == self._style:
            self._load_base_map()
