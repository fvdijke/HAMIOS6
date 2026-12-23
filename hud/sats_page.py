"""
HAMIOS 6 — Sats view: satellieten boven de echte kaart.

  links    passen van de gevolgde satellieten (komende 24 uur), met de melding
           5 minuten van tevoren; erboven de gevolgde satellieten en de knop
           naar de satellietbeheerder (v5: TLE-bronnen, selectie, banen)
  rechts   Doppler: zenders van de satellieten met gecorrigeerde down-/uplink,
           Tune en Follow via CAT
  midden   de kaart met posities, banen en footprints (satellietlaag staat aan)

Net als de Map view laat de pagina klikken buiten de panelen door naar de kaart.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QRegion
from PySide6.QtWidgets import QWidget, QPushButton

from . import style as S
from .dock import PanelButton
from .embed import EmbedPanel
from .glass import label
from .strings import t

def short_sat(name: str) -> str:
    """Naam zoals in de Passes-lijst (zonder toevoeging tussen haakjes, max. 18 tekens)."""
    return (name or "").split("(")[0].strip()[:18]


class RowFrame(QWidget):
    """Kader om de rijen van één satelliet in een tabel (doorzichtig, over de rijen heen).
    Het v5-onderdeel eronder blijft ongewijzigd; kolom 0 bevat de korte naam."""

    def __init__(self, table):
        super().__init__(table.viewport())
        self._table = table
        self.name = ""
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        table.viewport().installEventFilter(self)
        table.verticalScrollBar().valueChanged.connect(self.update)
        m = table.model()
        for sig in (m.dataChanged, m.rowsInserted, m.rowsRemoved, m.modelReset, m.layoutChanged):
            sig.connect(self.update)
        self.resize(table.viewport().size())

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if ev.type() == QEvent.Type.Resize:
            self.resize(obj.size())
        return False

    def rows(self) -> list[int]:
        t = self._table
        if not self.name:
            return []
        out = []
        for r in range(t.rowCount()):
            it = t.item(r, 0)
            if it is not None and it.text() == self.name:
                out.append(r)
        return out

    def set_name(self, name: str, scroll: bool = True):
        self.name = short_sat(name)
        rows = self.rows()
        if rows and scroll:                      # van de kaart: naar de eerste pass; uit de tabel: blijven staan
            self._table.scrollToItem(self._table.item(rows[0], 0))
        self.raise_()
        self.update()

    def paintEvent(self, _ev):
        from PySide6.QtGui import QColor, QPainter, QPen
        from PySide6.QtCore import QRectF
        rows = self.rows()
        if not rows:
            return
        t = self._table
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(S.ACCENT), 1.6))
        p.setBrush(QColor(255, 154, 31, 26))
        w = self.width()
        for r in rows:
            y, h = t.rowViewportPosition(r), t.rowHeight(r)
            if y + h < 0 or y > self.height():
                continue
            p.drawRoundedRect(QRectF(1.5, y + 1.5, w - 3, h - 3), 5, 5)
        p.end()


class SatsPage(QWidget):
    backdrop = "map"

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self.key = "sats"
        self._core = core
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        cfg = core.cfg

        from modules.extra_panels import SatPassesWidget
        self.passes_w = SatPassesWidget(cfg=cfg)
        self.passes_w.set_source(core.sat_source)
        self.passes_w.pass_soon.connect(core.on_sat_pass_soon)
        self.manage = QPushButton(t("sats.manage"))
        self.manage.setCursor(Qt.CursorShape.PointingHandCursor)
        self.manage.setFont(S.ui_font(12, QFont.Weight.DemiBold))
        self.manage.setStyleSheet(f"QPushButton {{ color: {S.ACCENT}; background: transparent;"
                                  f" border: 1px solid rgba(255,154,31,0.5); border-radius: 8px; padding: 4px 10px; }}"
                                  f"QPushButton:hover {{ background: {S.ACCENT}; color: {S.ACCENT_INK}; }}")
        self.manage.clicked.connect(lambda: core.open_sat_dialog(self.window()))
        self.passes = EmbedPanel(t("sats.passes"), self.passes_w, self, extra=[self.manage])

        self.tracked = label("", S.ui_font(12), S.TEXT_2)
        self.tracked.setWordWrap(True)
        self.passes.layout().insertWidget(1, self.tracked)

        from modules.doppler import DopplerWidget
        self.doppler_w = DopplerWidget(cfg=cfg, source=core.sat_source)
        self.doppler = EmbedPanel(t("sats.doppler"), self.doppler_w, self)
        fol = getattr(self.doppler_w, "_follow", None)
        if fol is not None:
            fol.setToolTip(t("sats.follow_tip"))
        from .tune_gate import tune_gate
        gate = tune_gate(core.cat)
        for w in (getattr(self.doppler_w, "_tune", None), fol):
            if w is not None:
                gate.bind(w)                             # afstemmen/volgen kan pas met radio

        from .launches_panel import LaunchesWidget
        self.launches_w = LaunchesWidget(core)
        self.launches = EmbedPanel(t("sats.launches"), self.launches_w, self)
        from .sstv_panel import SstvWidget
        self.sstv_w = SstvWidget(core)
        self.sstv = EmbedPanel(t("sats.sstv"), self.sstv_w, self)
        self._panels = {"passes": self.passes, "doppler": self.doppler, "launches": self.launches, "sstv": self.sstv}

        self.btn_manage = PanelButton("sats", t("sats.manage_short"), checkable=False)
        self.btn_manage.clicked.connect(lambda: core.open_sat_dialog(self.window()))
        sp = dict(getattr(cfg, "sats_panels", {}) or {})
        self.passes.setVisible(sp.get("passes", True))
        self.doppler.setVisible(sp.get("doppler", True))
        self.launches.setVisible(sp.get("launches", True))
        self.sstv.setVisible(sp.get("sstv", True))
        from .map_page import LayersPopup
        self.layers = LayersPopup(core, self, panels=[         # eigen lagen, los van de Kaart
            ("passes", t("sats.passes_short"), lambda: not self.passes.isHidden(),
             lambda on: self._show_panel("passes", on)),
            ("doppler", t("sats.doppler_short"), lambda: not self.doppler.isHidden(),
             lambda on: self._show_panel("doppler", on)),
            ("launches", t("sats.launches_short"), lambda: not self.launches.isHidden(),
             lambda on: self._show_panel("launches", on)),
            ("sstv", t("sats.sstv_short"), lambda: not self.sstv.isHidden(),
             lambda on: self._show_panel("sstv", on)),
        ], orbits=True, reset_positions=self._reset_positions)
        self.layers.hide()
        from .movable import make_movable
        for key, pnl in self._panels.items():
            make_movable(pnl, f"sats.{key}", cfg, lambda k=key: self._show_panel(k, False),
                         lambda: self._fit(force=True))
        make_movable(self.layers, "sats.layers", cfg, lambda: self.btn_layer.setChecked(False), self._place_layers)
        self.btn_layer = PanelButton("layers", t("dock.layers"))
        self.btn_layer.toggled.connect(self._toggle_layers)

        # Satelliet op de kaart aangeklikt: kader om zijn rijen in Passes
        tbl = getattr(self.passes_w, "_table", None)
        self.row_frame = RowFrame(tbl) if tbl is not None else None
        core.map.sat_clicked.connect(self._sat_clicked)
        if tbl is not None:                      # en andersom: pass aanklikken → ring op de kaart
            tbl.cellClicked.connect(self._pass_clicked)

        core.sats_changed.connect(self._refresh)
        self._refresh()
        self._fit_timer = QTimer(self)               # inhoud verandert (passen berekend, Doppler-lijst)
        self._fit_timer.timeout.connect(lambda: self.isVisible() and self._fit())
        self._fit_timer.start(1500)

    def dock_buttons(self):
        return {"layers": self.btn_layer, "manage": self.btn_manage}

    def prepare_show(self):
        """Vóór het tonen: panelen op hoogte en het masker klaar (geen verspringen)."""
        if self.width() > 0:
            self._fit(force=True)

    def showEvent(self, ev):
        super().showEvent(ev)
        self._core.use_layer_profile("sats")         # eigen lagen (standaard met satellieten)
        self.layers.sync()
        if self.btn_layer.isChecked():
            self.layers.show()
        self._place_layers()
        QTimer.singleShot(0, self, self._refresh)

    def hideEvent(self, ev):
        super().hideEvent(ev)
        if self.layers.parentWidget() is not self:
            self.layers.hide()

    def _toggle_layers(self, on: bool):
        win = self.window()
        host = win.centralWidget() if hasattr(win, "centralWidget") and win.centralWidget() else None
        if host is not None and self.layers.parentWidget() is not host:
            self.layers.setParent(host)                # bovenop alles, zoals bij de Kaart
        if on:
            self.layers.sync()
        self.layers.setVisible(on)
        self._place_layers()

    def _place_layers(self):
        from PySide6.QtCore import QPoint
        lay = self.layers
        lay.adjustSize()
        lw, lh = lay.sizeHint().width(), lay.sizeHint().height()
        pos = QPoint((self.width() - lw) // 2, self.height() - lh)
        host = lay.parentWidget()
        if host is not None and host is not self:
            pos = self.mapTo(host, pos)
        lay.setGeometry(pos.x(), pos.y(), lw, lh)
        from .movable import apply_pos
        apply_pos(lay)
        lay.raise_()

    def _show_panel(self, key: str, on: bool):
        from modules.config import save_config
        self._panels[key].setVisible(on)
        c = self._core.cfg
        sp = dict(getattr(c, "sats_panels", {}) or {})
        sp[key] = bool(on)
        c.sats_panels = sp
        save_config(c)
        self.layers.sync()                           # vinkje volgt (ook bij het kruisje op het paneel)
        self._fit(force=True)

    def apply_saved_panels(self):
        """Panelen en hun plek zoals in de instellingen staan (na het laden van een profiel)."""
        sp = dict(getattr(self._core.cfg, "sats_panels", {}) or {})
        for key, pnl in self._panels.items():
            if pnl.isHidden() == sp.get(key, True):
                self._show_panel(key, sp.get(key, True))
        self._fit(force=True)

    def _sat_clicked(self, name: str):
        if self.row_frame is not None:
            self.row_frame.set_name(name)
        self.select_doppler(name)

    def select_doppler(self, name: str) -> bool:
        """Doppler-paneel op deze satelliet zetten (aangeklikt op de kaart of in Passes).
        Niet als Follow aan staat: dan zou de radio ongemerkt naar een andere
        satelliet afstemmen. Geeft True als er gewisseld is."""
        combo = getattr(self.doppler_w, "_sat", None)
        if combo is None or not name:
            return False
        fol = getattr(self.doppler_w, "_follow", None)
        if fol is not None and fol.isChecked():
            return False
        i = combo.findData(name)
        if i < 0:                                # andere schrijfwijze: op de korte naam
            short = short_sat(name)
            i = next((j for j in range(combo.count()) if short_sat(combo.itemData(j) or "") == short), -1)
        if i < 0 or i == combo.currentIndex():
            return i >= 0
        combo.setCurrentIndex(i)                 # haalt zo nodig de zenders op (_on_sat)
        tick = getattr(self.doppler_w, "_tick", None)
        if tick is not None:
            tick()                               # meteen de nieuwe frequenties tonen
        return True

    def full_sat_name(self, short: str) -> str:
        """Volledige naam (zoals op de kaart) bij de korte naam uit de Passes-lijst."""
        lay = self._core.map._sat_layer
        names = list(getattr(lay, "_selected", None) or []) + list(getattr(self._core.cfg, "sat_selected", []) or [])
        for n in names:
            if short_sat(n) == short:
                return n
        return short

    def _pass_clicked(self, row: int, _col: int):
        tbl = self.row_frame._table if self.row_frame is not None else None
        it = tbl.item(row, 0) if tbl is not None else None
        if it is None:
            return
        short = it.text().strip()
        lay = self._core.map._sat_layer
        if self.row_frame.name == short:         # nog eens: uit (zoals op de kaart)
            name = ""
        else:
            name = self.full_sat_name(short)
        lay.set_highlight(name)
        self.row_frame.set_name(name, scroll=False)
        self.select_doppler(name)

    def _reset_positions(self):
        from .movable import reset_all
        reset_all(self._core.cfg, "sats.")
        self._fit(force=True)
        self._place_layers()

    def _refresh(self):
        sel = list(getattr(self._core.cfg, "sat_selected", []) or [])
        if sel:
            names = ", ".join(n.split("(")[0].strip() for n in sel[:8])
            more = f" +{len(sel) - 8}" if len(sel) > 8 else ""
            self.tracked.setText(t("sats.tracked", names=names + more))
        else:
            self.tracked.setText(t("sats.none"))
        if hasattr(self.passes_w, "refresh"):
            self.passes_w.refresh()
        st = getattr(self.passes_w, "_status", None)
        if st is not None:          # v5-regel "kies via 🛰 Satellite" dubbelt met onze eigen melding
            st.setVisible(bool(sel))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit()

    def _fit(self, force: bool = False):
        """Passes en Doppler zo hoog als hun inhoud, nooit hoger dan het scherm."""
        from .embed import fit_height
        w, h = self.width(), self.height()
        pw = min(560, int(w * 0.38))
        dw = min(640, int(w * 0.40))       # ruim genoeg voor de omschrijving van de zenders (ISS: ~630 px)
        ph = max(180, min(h, fit_height(self.passes)))
        dh = max(180, min(h, fit_height(self.doppler)))
        lw = min(560, int(w * 0.36))
        gap = 10
        need = max(200, self.launches.minimumSizeHint().height())     # nooit kleiner dan de inhoud
        if not self.launches.isHidden():                               # Doppler laat ruimte voor Lanceringen
            dh = max(180, min(dh, h - need - gap))                     # (de tabel scrolt dan)
        ly = dh + gap if not self.doppler.isHidden() else 0          # onder Doppler (rechts)
        lh = min(h, max(need, min(h - ly, fit_height(self.launches))))
        if ly + lh > h:                                               # past niet: dan maar over Doppler heen
            ly = max(0, h - lh)
        sh = min(h, max(self.sstv.minimumSizeHint().height(), self.sstv.sizeHint().height(), 150))
        if not self.sstv.isHidden() and not self.passes.isHidden():    # onder Passes (links)
            ph = max(180, min(ph, h - sh - gap))
        sy = min(ph + gap if not self.passes.isHidden() else 0, max(0, h - sh))
        want = {self.passes: (0, 0, pw, ph), self.sstv: (0, sy, pw, sh), self.doppler: (w - dw, 0, dw, dh),
                self.launches: (w - lw, ly, lw, lh)}
        from .movable import apply_pos
        if not force and not (getattr(self._core.cfg, "panel_pos", None) or {}) and all(
                p.geometry().getRect() == r for p, r in want.items()):
            return
        before = [p.geometry() for p in want]
        for p, r in want.items():
            p.setGeometry(*r)
        apply_pos(*want)                                 # versleepte panelen: eigen plek
        if not force and before == [p.geometry() for p in want]:
            return
        region = QRegion()
        for pnl in want:
            if not pnl.isHidden():
                region = region.united(QRegion(pnl.geometry()))
        if region.isEmpty():
            region = QRegion(0, 0, 1, 1)
        self.setMask(region)
        from .window import share_mask
        share_mask(self, region)
