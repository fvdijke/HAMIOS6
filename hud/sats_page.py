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

        self.btn_manage = PanelButton("sats", t("sats.manage_short"), checkable=False)
        self.btn_manage.clicked.connect(lambda: core.open_sat_dialog(self.window()))
        self.btn_layer = PanelButton("layers", t("sats.on_map"))
        self.btn_layer.setChecked(bool(getattr(cfg, "sat_visible", False)))
        self.btn_layer.toggled.connect(lambda on: core.set_layer("sat_visible", on))

        core.sats_changed.connect(self._refresh)
        self._refresh()
        self._fit_timer = QTimer(self)               # inhoud verandert (passen berekend, Doppler-lijst)
        self._fit_timer.timeout.connect(lambda: self.isVisible() and self._fit())
        self._fit_timer.start(1500)

    def dock_buttons(self):
        return [self.btn_manage, self.btn_layer]

    def prepare_show(self):
        """Vóór het tonen: panelen op hoogte en het masker klaar (geen verspringen)."""
        if self.width() > 0:
            self._fit(force=True)

    def showEvent(self, ev):
        super().showEvent(ev)
        # Op het Sats-scherm wil je de satellieten zien
        if not getattr(self._core.cfg, "sat_visible", False):
            self.btn_layer.setChecked(True)
        QTimer.singleShot(0, self, self._refresh)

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
        region = QRegion(self.passes.geometry()).united(QRegion(self.doppler.geometry()))
        self.setMask(region)
        from .window import share_mask
        share_mask(self, region)
