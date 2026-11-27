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
from PySide6.QtWidgets import QWidget, QPushButton, QHBoxLayout, QLabel

from . import style as S
from .dock import PanelButton
from .embed import EmbedPanel
from .glass import label
from .strings import t

_CHIP = ("color: %s; background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.08);"
         " border-radius: 12px; padding: 3px 10px;" % S.TEXT)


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

        self.btn_manage = PanelButton("sats", t("sats.manage_short"), checkable=False)
        self.btn_manage.clicked.connect(lambda: core.open_sat_dialog(self.window()))
        sp = dict(getattr(cfg, "sats_panels", {}) or {})
        self.passes.setVisible(sp.get("passes", True))
        self.doppler.setVisible(sp.get("doppler", True))
        from .map_page import LayersPopup
        self.layers = LayersPopup(core, self, panels=[         # eigen lagen, los van de Kaart
            ("passes", t("sats.passes_short"), lambda: not self.passes.isHidden(),
             lambda on: self._show_panel("passes", on)),
            ("doppler", t("sats.doppler_short"), lambda: not self.doppler.isHidden(),
             lambda on: self._show_panel("doppler", on)),
        ], orbits=True)
        self.layers.hide()
        self.btn_layer = PanelButton("layers", t("dock.layers"))
        self.btn_layer.toggled.connect(self._toggle_layers)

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
        lay.raise_()

    def _show_panel(self, key: str, on: bool):
        from modules.config import save_config
        (self.passes if key == "passes" else self.doppler).setVisible(on)
        c = self._core.cfg
        sp = dict(getattr(c, "sats_panels", {}) or {})
        sp[key] = bool(on)
        c.sats_panels = sp
        save_config(c)
        self._fit(force=True)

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
        dw = min(400, int(w * 0.28))
        ph = max(180, min(h, fit_height(self.passes)))
        dh = max(180, min(h, fit_height(self.doppler)))
        if not force and (self.passes.geometry().getRect() == (0, 0, pw, ph)
                          and self.doppler.geometry().getRect() == (w - dw, 0, dw, dh)):
            return
        self.passes.setGeometry(0, 0, pw, ph)
        self.doppler.setGeometry(w - dw, 0, dw, dh)
        region = QRegion()
        for pnl in (self.passes, self.doppler):
            if not pnl.isHidden():
                region = region.united(QRegion(pnl.geometry()))
        if region.isEmpty():
            region = QRegion(0, 0, 1, 1)
        self.setMask(region)
        from .window import share_mask
        share_mask(self, region)
