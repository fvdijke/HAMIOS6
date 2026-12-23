"""
HAMIOS 6 — the decoder's own map.

A separate map panel next to the decoder, with its own layers: it does not
touch the main map and the main map's layers do not touch it. It shows the
stations the decoder heard (dots in the band colour, a great-circle line from
the QTH, the callsign), with optional day/night, grey line, lat/lon grid and
Maidenhead squares underneath.

The panel is light on purpose: it draws the same styled map picture as the main
map, but none of the live feeds (lightning, DX spots, PSKReporter, satellites)
run here. Wheel = zoom around the mouse, drag = pan, right click = whole world,
hover = what was received, click on a station = pick it (same as in the list).

The map style is its own choice too (cfg.digi_map_style; "" = as the main map), with
vector coastlines as a layer. Layer choices are saved in cfg.digi_map_layers ({"paths": True, ...}), the text size
(callsigns, grid and Maidenhead labels) in cfg.digi_map_font_px: screen pixels, whatever the panel size.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QGraphicsItem, QGraphicsPixmapItem, QGraphicsScene, QGraphicsView, QGridLayout,
                               QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)

from modules import mapview as _mv
from modules.config import save_config
from modules.digi.map_layer import DigiStationsLayer

KEEP_MIN = (0, 5, 10, 15, 30, 60, 120, 360, 720, 1440)   # decoder map › Keep (minutes, 0 = for good)

from . import style as S
from .glass import GlassPanel, label
from .listen_common import pill
from .strings import t

# in a logical order: the map itself, then sky, then the stations
LAYERS = ("coast", "borders", "countries", "grid", "maidenhead", "night", "grayline", "paths", "labels")
DEFAULTS = {"paths": True, "labels": True, "night": True, "grayline": True, "coast": False, "borders": True,
            "grid": False, "maidenhead": False, "countries": False}
NIGHT_REFRESH_MS = 60_000
MAIN_FIT = 1920 / 4096          # scale of the main map on a full-HD screen: dots and labels as big as there
CALL_PT = 15                    # callsign labels of the heard stations (main map: 9)
FONT_PX = (8, 9, 10, 11, 12, 13, 14, 16, 18, 20, 22, 24)   # text size choices (screen pixels)
DEFAULT_PX = 12


def layer_state(cfg) -> dict:
    """Saved layer choices, missing ones at their default."""
    saved = getattr(cfg, "digi_map_layers", None) or {}
    return {k: bool(saved.get(k, DEFAULTS[k])) for k in LAYERS}


class _ImageItem(QGraphicsItem):
    """A QImage stretched over the whole map (night, grey line)."""

    def __init__(self, z: float):
        super().__init__()
        self.setZValue(z)
        self.image: QImage | None = None
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, _mv.MAP_W, _mv.MAP_H)

    def set_image(self, img: QImage | None):
        self.image = img
        self.update()

    def paint(self, painter: QPainter, option, widget=None):
        if self.image is not None and not self.image.isNull():
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.drawImage(QRectF(0, 0, _mv.MAP_W, _mv.MAP_H), self.image)


class DigiMapView(QGraphicsView):
    """The map itself: base picture + own layers + the decoder's stations."""
    station_clicked = Signal(str)
    band_toggled = Signal(str, bool)             # legend chip clicked: band shown / hidden
    view_changed = Signal()                      # zoomed or moved by the user (to be saved)
    PAN_MIN = 4                                  # pixels before a press becomes a pan

    def __init__(self, stations: DigiStationsLayer, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(0, 0, _mv.MAP_W, _mv.MAP_H, self)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setBackgroundBrush(QBrush(QColor(9, 13, 19)))
        self.setStyleSheet("background: transparent; border: none;")
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)

        self.base = QGraphicsPixmapItem()
        self.base.setZValue(0)
        self.base.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self._scene.addItem(self.base)
        self.night = _ImageItem(1)
        self.grayline = _ImageItem(2)
        self.grid = _mv.GraticuleItem()
        self.maidenhead = _mv.MaidenheadItem()
        self.countries = _mv.DXCCOverlayItem(declutter=True)       # callsign prefix + country name (as on the main map)
        for it in (self.night, self.grayline, self.grid, self.maidenhead, self.countries):
            self._scene.addItem(it)
        from .coast import CoastLayer
        self.coast = CoastLayer()                    # vector coastlines and islands (own copy)
        self.coast.setVisible(False)
        self._scene.addItem(self.coast)
        from .borders import BorderLayer
        self.borders = BorderLayer()                 # country borders (data shared with the main map)
        self._scene.addItem(self.borders)
        self._coast_wanted = False
        self._coast_loader = None
        self.style = "classic"                       # style of the picture shown (for coastline colours)
        self.stations = stations
        self.font_px = DEFAULT_PX                    # text size on screen (panel: Text)
        stations.set_font_size(CALL_PT)              # callsigns bigger than on the main map
        self._scene.addItem(stations)
        self.legend = QWidget(self)                  # band chips as in the decoder panel (= path colours)
        self._legend_box = QHBoxLayout(self.legend)
        self._legend_box.setContentsMargins(0, 0, 0, 0)
        self._legend_box.setSpacing(6)
        self._legend_btns: dict = {}
        self.legend.hide()
        self._legend_key = None
        self._legend_timer = QTimer(self)
        self._legend_timer.setInterval(2000)
        self._legend_timer.timeout.connect(self.update_legend)
        self._items = {"night": self.night, "grayline": self.grayline,
                       "grid": self.grid, "maidenhead": self.maidenhead, "countries": self.countries}

        self._press: QPointF | None = None
        self._moved = False
        self._zoomed = False                     # zoomed in: a resize keeps the zoom
        self._card: QLabel | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(NIGHT_REFRESH_MS)
        self._timer.timeout.connect(self.refresh_night)

    # ── content ──
    def set_base(self, pix: QPixmap | None):
        if pix is None or pix.isNull():
            pix = QPixmap(_mv.MAP_W, _mv.MAP_H)
            pix.fill(QColor(27, 58, 92))
        self.base.setPixmap(pix)
        self.base.setScale(_mv.MAP_W / max(1, pix.width()))

    def refresh_night(self):
        try:
            night, gray = _mv.render_night_gray(*_mv._subsolar_point())
        except Exception:                        # model not available: just no shading
            night = gray = None
        self.night.set_image(night)
        self.grayline.set_image(gray)

    def set_layer(self, key: str, on: bool):
        if key == "paths":
            self.stations.show_paths = on
            self.stations.update()
        elif key == "labels":
            self.stations.show_labels = on
            self.stations.update()
        elif key == "coast":
            self._coast_wanted = on
            self._sync_coast()
        elif key == "borders":
            self.borders.show_borders(on)
        elif key in self._items:
            self._items[key].setVisible(on)

    def set_style_name(self, style: str):
        """Style of the base picture: coastline colours follow it; 'vector' = the coastlines are the map."""
        self.style = style
        self.coast.set_style(style)
        self.borders.set_style(style)
        self._sync_coast()

    def _sync_coast(self):
        on = self._coast_wanted or self.style == "vector"
        self.coast.setVisible(on)
        if on and not self.coast.loaded:
            main = getattr(self, "main_coast", None)
            if main is not None and main.loaded:     # the main map already has them: share the data
                self.coast.set_data(main._lods)
            elif self._coast_loader is None:
                from .coast import CoastLoader
                t = CoastLoader()
                t.ready.connect(self.coast.set_data)
                t.finished.connect(lambda: setattr(self, "_coast_loader", None))
                t.finished.connect(t.deleteLater)
                _mv._layers.keep_thread_alive(t)
                self._coast_loader = t
                t.start()

    def update_legend(self):
        """Legend at the bottom left: a chip per band heard, like the decoder's own band chips.
        Click = that band off / on the map (the decoder follows)."""
        from modules.digi.map_layer import BANDS, band_color
        heard = self.stations.bands_heard() if hasattr(self.stations, "bands_heard") else {}
        hidden = set(getattr(self.stations, "_hidden", set()) or ())
        order = [n for n, _a, _b in BANDS if n in heard] + ([""] if "" in heard else [])
        if list(self._legend_btns) != order:
            while self._legend_box.count():
                w = self._legend_box.takeAt(0).widget()
                if w:
                    w.deleteLater()
            self._legend_btns = {}
            for b in order:
                col = band_color(b)
                btn = QPushButton(f"● {b or '?'}", self.legend)
                btn.setCheckable(True)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setStyleSheet(f"QPushButton {{ color: {S.MUTED}; background: rgba(9,13,19,0.82); border: 1px solid"
                                  " rgba(255,255,255,0.08); border-radius: 8px; padding: 2px 7px; font-size: 11px; }"
                                  f"QPushButton:checked {{ color: {col}; border-color: {col}; }}")
                btn.toggled.connect(lambda on, b=b: self._legend_toggled(b, on))
                self._legend_box.addWidget(btn)
                self._legend_btns[b] = btn
        for b, btn in self._legend_btns.items():
            btn.blockSignals(True)
            btn.setChecked(b not in hidden)
            btn.blockSignals(False)
            btn.setToolTip(t("digi.band_tip", n=heard.get(b, 0)))
        self.legend.setVisible(bool(order))
        if order:
            self.legend.adjustSize()
        self._place_legend()

    def _legend_toggled(self, band: str, on: bool):
        hidden = set(getattr(self.stations, "_hidden", set()) or ())
        (hidden.discard if on else hidden.add)(band)
        self.stations.set_hidden_bands(hidden)
        self.band_toggled.emit(band, on)

    def _place_legend(self):
        if not self.legend.isHidden():
            self.legend.move(10, max(4, self.viewport().height() - self.legend.height() - 10))

    def start(self):
        self.refresh_night()
        self._timer.start()
        self.update_legend()
        self._legend_timer.start()

    def stop(self):
        self._timer.stop()
        self._legend_timer.stop()
        self._show_card(None, None)

    # ── view ──
    def _fit_scale(self) -> float:
        vw = self.viewport().width() or 1
        vh = self.viewport().height() or 1
        return min(vw / _mv.MAP_W, vh / _mv.MAP_H)

    def reset_view(self):
        s = self._fit_scale()
        self.resetTransform()
        self.scale(s, s)
        self.centerOn(_mv.MAP_W / 2, _mv.MAP_H / 2)
        self._zoomed = False
        self.view_changed.emit()
        self.stations.size_k = max(1.0, MAIN_FIT / s)
        # labels are drawn at whole-map scale: in a smaller panel 8 pt became ~3 px
        self._apply_fonts()

    def view_state(self) -> list:
        """[zoom relative to the whole map, centre x, centre y] ([] = whole map)."""
        if not self._zoomed:
            return []
        c = self.mapToScene(self.viewport().rect().center())
        return [round(self.transform().m11() / self._fit_scale(), 4), round(c.x(), 1), round(c.y(), 1)]

    def restore_view(self, st) -> None:
        """Back to a saved zoom and centre; nothing (or rubbish) saved: the whole map."""
        self.blockSignals(True)                  # no half-way saves while putting it back
        try:
            self.reset_view()
            z, x, y = (float(v) for v in st)
            if 1.0 < z <= 32.0:
                self.scale(z, z)
                self.centerOn(x, y)
                self._zoomed = True
        except (TypeError, ValueError):
            pass
        finally:
            self.blockSignals(False)

    def set_font_px(self, px: int):
        self.font_px = int(px)
        self._apply_fonts()

    def _apply_fonts(self):
        """Callsigns and grid/Maidenhead labels at the chosen size, whatever the panel size."""
        s = self._fit_scale()
        px = self.font_px
        # all labels are drawn at whole-map scale (pt × 1.333 × scale = screen px); the callsigns
        # also get the stations' size factor. Without this 8 pt became ~3 px in a small panel.
        self.stations.set_font_size(max(6, round(px / (1.333 * s * self.stations.size_k))))
        fs = int(round(max(6, min(90, px / (1.333 * s)))))
        self.grid.set_font_size(fs)
        self.maidenhead.set_font_size(fs)
        self.countries.set_font_size(fs)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._place_legend()
        if not self._zoomed or self.transform().m11() < self._fit_scale():
            self.reset_view()

    def wheelEvent(self, ev):
        factor = 1.15 if ev.angleDelta().y() > 0 else 1 / 1.15
        fs = self._fit_scale()
        if self.transform().m11() * factor > fs * 32:
            return
        pos = ev.position().toPoint()
        before = self.mapToScene(pos)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.scale(factor, factor)
        after = self.mapToScene(pos)
        self.translate(after.x() - before.x(), after.y() - before.y())
        self._zoomed = True
        if self.transform().m11() < fs * 1.001:
            self.reset_view()
        self.view_changed.emit()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.RightButton:
            self.reset_view()
            return
        if ev.button() == Qt.MouseButton.LeftButton:
            self._press = ev.position()
            self._moved = False
            ev.accept()
            return
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self._press is not None and ev.buttons() & Qt.MouseButton.LeftButton:
            d = ev.position() - self._press
            if self._moved or abs(d.x()) + abs(d.y()) >= self.PAN_MIN:
                self._moved = True
                self._show_card(None, None)
                s = self.transform().m11() or 1
                self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
                self.translate(d.x() / s, d.y() / s)
                self._press = ev.position()
            return
        self._hover(ev.position())
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton and self._press is not None:
            if not self._moved:
                p = self.mapToScene(ev.position().toPoint())
                call = self.stations.station_at(p.x(), p.y(), self._radius())
                if call:
                    self.station_clicked.emit(call)
            else:
                self.view_changed.emit()
            self._press = None
            return
        super().mouseReleaseEvent(ev)

    def leaveEvent(self, ev):
        self._show_card(None, None)
        super().leaveEvent(ev)

    def hideEvent(self, ev):
        self._show_card(None, None)
        super().hideEvent(ev)

    def _radius(self) -> float:
        return max(6.0, 14.0 / (self.transform().m11() or 1))

    def _hover(self, pos: QPointF):
        p = self.mapToScene(pos.toPoint())
        rows = self.stations.tooltip_at(p.x(), p.y(), self._radius())
        self._show_card(rows, pos.toPoint())

    def _show_card(self, rows, vp_pos):
        """Same card as on the main map: what was received from this station."""
        if not rows:
            if self._card is not None:
                self._card.hide()
            return
        if self._card is None:
            lbl = QLabel(self.viewport(), Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
            lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            lbl.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            lbl.setTextFormat(Qt.TextFormat.RichText)
            lbl.setStyleSheet("QLabel { background:#1A1D22; border:1px solid #3A4A60;"
                              " border-radius:4px; padding:5px 9px; font-size:9pt; color:#E0E6EE; }")
            self._card = lbl
        lbl = self._card
        lbl.setText("<br>".join(rows))
        lbl.adjustSize()
        vp = self.viewport()
        px = min(vp_pos.x() + 16, vp.width() - lbl.width() - 4)
        py = vp_pos.y() - lbl.height() - 12
        if py < 4:
            py = vp_pos.y() + 24
        lbl.move(vp.mapToGlobal(QPoint(max(4, px), max(4, py))))
        lbl.show()


class DigiMapPanel(GlassPanel):
    """Floating panel: title, a pill per layer, and the map."""
    closed = Signal()
    station_clicked = Signal(str)
    band_toggled = Signal(str, bool)
    keep_changed = Signal(int)                    # minutes; 0 = for good
    clear_requested = Signal()                    # stations and paths off the map

    def __init__(self, core, stations: DigiStationsLayer, parent=None):
        super().__init__(parent, fill=QColor(9, 13, 19), stroke=QColor(255, 255, 255, 56))
        self.core, self.cfg = core, core.cfg
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 14)
        v.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(6)
        head.addWidget(label(t("digimap.title"), S.display_font(16), S.TEXT))
        from .glass import beta_badge
        head.addWidget(beta_badge(), 0, Qt.AlignmentFlag.AlignVCenter)
        head.addStretch(1)
        self.clear_btn = QPushButton(t("digi.clear_map"))
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.setToolTip(t("digi.clear_map_tip"))
        self.clear_btn.setStyleSheet(f"QPushButton {{ color: {S.TEXT_2}; background: transparent; border: 1px solid"
                                     " rgba(255,255,255,0.14); border-radius: 8px; padding: 4px 10px; font-size: 12px; }"
                                     f"QPushButton:hover {{ color: {S.TEXT}; border-color: {S.CYAN}; }}")
        self.clear_btn.clicked.connect(self.clear_requested)
        head.addWidget(self.clear_btn)
        v.addLayout(head)
        # the layer pills on two rows of their own: room for their names
        pills = QGridLayout()
        pills.setSpacing(6)
        pills.addWidget(label(t("digimap.layers"), S.ui_font(12), S.MUTED), 0, 0)
        per_row = (len(LAYERS) + 1) // 2
        self.view = DigiMapView(stations, self)
        self._view_save = QTimer(self)                # zoom / move: saved once the user stops
        self._view_save.setSingleShot(True)
        self._view_save.setInterval(800)
        self._view_save.timeout.connect(self._save_view)
        self.view.view_changed.connect(self._view_save.start)
        self.view.main_coast = getattr(getattr(core, "map", None), "_coast", None)   # share loaded coastlines
        self.view.station_clicked.connect(self.station_clicked)
        self.view.band_toggled.connect(self.band_toggled)
        self.pills = {}
        state = layer_state(self.cfg)
        for i, key in enumerate(LAYERS):
            b = pill(t(f"digimap.layer.{key}"))
            b.setFixedHeight(28)
            b.setFont(S.ui_font(11, QFont.Weight.DemiBold))
            b.setToolTip(t(f"digimap.layer.{key}_tip"))
            b.setChecked(state[key])
            b.toggled.connect(lambda on, k=key: self._layer_toggled(k, on))
            pills.addWidget(b, i // per_row, 1 + i % per_row)
            self.pills[key] = b
            self.view.set_layer(key, state[key])
        pills.setColumnStretch(per_row + 1, 1)
        v.addLayout(pills)
        v.addWidget(self.view, 1)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        hint = label(t("digimap.hint"), S.ui_font(11), S.MUTED)
        hint.setWordWrap(True)
        foot.addWidget(hint, 1)
        from PySide6.QtWidgets import QComboBox
        from . import map_styles as MS
        foot.addWidget(label(t("digimap.style"), S.ui_font(12), S.MUTED))
        self.style_box = QComboBox()
        self.style_box.setToolTip(t("digimap.style_tip"))
        self.style_box.addItem(t("digimap.style_main"), "")
        for st in MS.STYLES:
            if MS.is_available(st):                  # night/relief only once downloaded on the main map
                self.style_box.addItem(t(f"map.{st}"), st)
        want = self._own_style()
        self.style_box.setCurrentIndex(max(0, self.style_box.findData(want)))
        self.style_box.currentIndexChanged.connect(lambda n: self._style_chosen(self.style_box.itemData(n)))
        foot.addWidget(self.style_box)
        foot.addSpacing(8)
        foot.addWidget(label(t("digimap.font"), S.ui_font(12), S.MUTED))
        self.font_box = QComboBox()
        for px in FONT_PX:
            self.font_box.addItem(f"{px} px", px)
        self.font_box.setToolTip(t("digimap.font_tip"))
        want = int(getattr(self.cfg, "digi_map_font_px", DEFAULT_PX) or DEFAULT_PX)
        i = min(range(len(FONT_PX)), key=lambda n: abs(FONT_PX[n] - want))
        self.font_box.setCurrentIndex(i)
        self.view.set_font_px(FONT_PX[i])
        self.font_box.currentIndexChanged.connect(lambda n: self._font_chosen(self.font_box.itemData(n)))
        foot.addWidget(self.font_box)
        foot.addSpacing(8)
        foot.addWidget(label(t("digimap.keep"), S.ui_font(12), S.MUTED))
        self.keep_box = QComboBox()
        for m in KEEP_MIN:
            self.keep_box.addItem(t("digimap.keep_forever") if m == 0 else
                                  t("digimap.keep_h", n=m // 60) if m >= 60 else t("digimap.keep_m", n=m), m)
        self.keep_box.setToolTip(t("digimap.keep_tip"))
        want = int(getattr(self.cfg, "digi_map_keep_min", 15) or 0)
        i = self.keep_box.findData(want)
        if i < 0:                                            # a value set elsewhere: show it too
            self.keep_box.addItem(t("digimap.keep_m", n=want), want)
            i = self.keep_box.count() - 1
        self.keep_box.setCurrentIndex(i)
        self.keep_box.currentIndexChanged.connect(lambda n: self.keep_changed.emit(int(self.keep_box.itemData(n))))
        foot.addWidget(self.keep_box)
        from .listen_common import FIELD_QSS                 # floating panel: no window style to inherit
        for box in (self.style_box, self.font_box, self.keep_box):
            box.setStyleSheet(FIELD_QSS)
            box.setMinimumHeight(30)
        v.addLayout(foot)
        self._style_thread = None
        m = getattr(core, "map", None)
        if m is not None and hasattr(m, "style_changed"):
            m.style_changed.connect(lambda _s: self.sync_base() if not self._own_style() else None)
        self.sync_base()
        self.setMinimumSize(420, 300)
        self.hide()

    def _own_style(self) -> str:
        own = getattr(self.cfg, "digi_map_style", "") or ""
        from . import map_styles as MS
        return MS.resolve(own) if own else ""

    def sync_base(self):
        """The base picture: the chosen style, or the main map's (without its overlays)."""
        own = self._own_style()
        if own:
            self._load_style(own)
            return
        m = getattr(self.core, "map", None)
        pix = getattr(m, "_base_src", None) if m is not None else None
        if pix is None and m is not None and hasattr(m, "_base_map"):
            pix = m._base_map.pixmap()
        self.view.set_base(pix)
        self.view.set_style_name(getattr(m, "style", "classic") if m is not None else "classic")

    def _load_style(self, style: str):
        """Own style: from the main map's style cache, or rendered once (and cached the same way)."""
        from . import map_canvas as MC
        from . import map_styles as MS
        self.view.set_style_name(style)              # coastlines follow at once, the picture when rendered
        src = MC._source_file()
        if not src or not MS.is_available(style):
            self.view.set_base(None)
            self.view.set_style_name(style)
            return
        key = MC._cache_key(src, style)
        cached = QImage(MC._cache_file(style))
        if not cached.isNull() and cached.text("hamios6") == key and cached.width() == _mv.MAP_W:
            self.view.set_base(QPixmap.fromImage(cached))
            self.view.set_style_name(style)
            return
        t = MS.StyleRenderThread(style, QImage(src), _mv.MAP_W, _mv.MAP_H, MC._cache_file(style), key)
        t.done.connect(self._on_style_rendered)
        t.finished.connect(lambda: setattr(self, "_style_thread", None))
        t.finished.connect(t.deleteLater)
        _mv._layers.keep_thread_alive(t)
        self._style_thread = t
        t.start()

    def _on_style_rendered(self, style: str, img: QImage):
        if img.isNull() or style != self._own_style():
            return                                   # meanwhile another style was chosen
        self.view.set_base(QPixmap.fromImage(img))
        self.view.set_style_name(style)

    def _style_chosen(self, style: str):
        self.cfg.digi_map_style = style or ""
        save_config(self.cfg)
        self.sync_base()

    def _font_chosen(self, px: int):
        self.view.set_font_px(px)
        self.cfg.digi_map_font_px = int(px)
        save_config(self.cfg)

    def _layer_toggled(self, key: str, on: bool):
        self.view.set_layer(key, on)
        d = layer_state(self.cfg)
        d[key] = bool(on)
        self.cfg.digi_map_layers = d
        save_config(self.cfg)

    def open(self):
        self.sync_base()
        self.view.stations.set_qth(self.cfg.qth_lat, self.cfg.qth_lon)
        self.view.start()
        self.show()
        QTimer.singleShot(0, lambda: self.view.restore_view(getattr(self.cfg, "digi_map_view", None)))

    def _save_view(self):
        if self.isHidden():
            return
        st = self.view.view_state()
        if st != list(getattr(self.cfg, "digi_map_view", []) or []):
            self.cfg.digi_map_view = st
            save_config(self.cfg)

    def hide_panel(self):
        self.view.stop()
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.hide_panel()
            return
        super().keyPressEvent(ev)
