"""
HAMIOS 6 — Instellingen → Resources: alle gegevensbronnen in HUD-stijl.

Per bron: wat hij levert, waar hij vandaan komt, hoe vaak hij ververst (aan te
passen), wanneer dat het laatst lukte, en een knop 'nu verversen'. De tijden staan
in hud/sources.py en worden door Core toegepast.
"""

from __future__ import annotations

import datetime as _dt

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget

from modules import qtime as QT

from . import sources as SRC
from . import style as S
from .qtutil import on
from .strings import t


def _lbl(text: str, font, color: str, wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    lb.setFont(font)
    lb.setStyleSheet(f"color: {color}; background: transparent;")
    lb.setWordWrap(wrap)
    return lb


class SourcesPanel(QWidget):
    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self.spins: dict[str, QSpinBox] = {}
        self.status: dict[str, QLabel] = {}
        self.buttons: dict[str, QPushButton] = {}
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addWidget(_lbl(t("src.intro"), S.ui_font(12), S.TEXT_2, wrap=True))

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(4)
        head = S.ui_font(11, QFont.Weight.DemiBold)
        head.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        for col, key in enumerate(("src.col.source", "src.col.every", "src.col.last", "")):
            if key:
                grid.addWidget(_lbl(t(key).upper(), head, S.MUTED), 0, col)
        row = 1
        for s in SRC.SOURCES:
            info = QVBoxLayout()
            info.setSpacing(1)
            info.addWidget(_lbl(s.name, S.ui_font(13, QFont.Weight.DemiBold), S.TEXT))
            info.addWidget(_lbl(f"{t('src.' + s.key)}  ·  {s.site}", S.ui_font(11), S.MUTED, wrap=True))
            box = QWidget()
            box.setLayout(info)
            box.setStyleSheet("background: transparent;")
            grid.addWidget(box, row, 0)

            if s.kind == "timed":
                sp = QSpinBox()
                lo = 0 if s.can_off else int(s.lo)
                sp.setRange(lo, int(s.hi))
                sp.setSuffix(" " + t(f"src.unit.{s.unit}"))
                if s.can_off:
                    sp.setSpecialValueText(t("src.off"))
                sp.setFixedWidth(116)
                sp.setValue(int(SRC.value(core.cfg, s.key)))
                sp.valueChanged.connect(lambda val, k=s.key: self._changed(k, val))
                sp.setToolTip(t("src.range", lo=int(s.lo), hi=int(s.hi), unit=t(f"src.unit.{s.unit}")))
                self.spins[s.key] = sp
                grid.addWidget(sp, row, 1)
            else:
                grid.addWidget(_lbl(t(f"src.kind.{s.kind}"), S.ui_font(12), S.TEXT_2), row, 1)

            st = _lbl("—", S.mono_font(12), S.MUTED)
            self.status[s.key] = st
            grid.addWidget(st, row, 2)

            if s.kind != "once":
                b = QPushButton(t("src.now"))
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setToolTip(t("src.now_tip"))
                b.clicked.connect(lambda _=False, k=s.key: self._refresh(k))
                if s.kind == "live":
                    b.setEnabled(False)
                    b.setToolTip(t("src.live_tip"))
                self.buttons[s.key] = b
                grid.addWidget(b, row, 3)

            if s.key == "tle":                          # per satellietbron aan/uit
                row += 1
                grid.addWidget(self._sat_sources(), row, 0, 1, 4)

            line = QWidget()
            line.setFixedHeight(1)
            line.setStyleSheet("background: rgba(255,255,255,0.06);")
            grid.addWidget(line, row + 1, 0, 1, 4)
            row += 2
        from modules.antenna.refs import REFS                  # built in: nothing to fetch, but named here
        head = _lbl(t("src.ant_head"), S.ui_font(12, QFont.Weight.DemiBold), S.ACCENT, wrap=True)
        head.setContentsMargins(12, 12, 0, 2)
        grid.addWidget(head, row, 0, 1, 4)
        row += 1
        self.refs = []
        for key, name, site in REFS:
            info = QVBoxLayout()
            info.setSpacing(1)
            info.addWidget(_lbl(name, S.ui_font(13, QFont.Weight.DemiBold), S.TEXT, wrap=True))
            info.addWidget(_lbl(f"{t('src.ant_' + key)}  ·  {site}", S.ui_font(11), S.MUTED, wrap=True))
            box = QWidget()
            box.setLayout(info)
            box.setStyleSheet("background: transparent;")
            grid.addWidget(box, row, 0)
            grid.addWidget(_lbl(t("src.kind.ref"), S.ui_font(12), S.TEXT_2), row, 1)
            self.refs.append(key)
            row += 1
        grid.setColumnStretch(0, 1)
        v.addLayout(grid)

        foot = QHBoxLayout()
        reset = QPushButton(t("src.reset"))
        reset.clicked.connect(self._reset)
        foot.addWidget(reset)
        foot.addStretch(1)
        v.addLayout(foot)

        on(self, core.source_status_changed, self._show_status)
        for k in self.status:
            self._show_status(k)

    def _sat_sources(self) -> QWidget:
        from PySide6.QtWidgets import QCheckBox
        from modules import tle_sources as TS
        from .checks import CHECK_QSS
        box = QWidget()
        box.setStyleSheet(f"QWidget {{ background: transparent; }}"
                          f"QCheckBox {{ color: {S.TEXT_2}; spacing: 8px; }}" + CHECK_QSS)
        v = QVBoxLayout(box)
        v.setContentsMargins(14, 2, 0, 6)
        v.setSpacing(2)
        v.addWidget(_lbl(t("src.satsrc"), S.ui_font(11, QFont.Weight.DemiBold), S.MUTED, wrap=True))
        self.sat_checks: dict = {}
        on_now = getattr(self._core.cfg, "sat_sources", None) or {}
        for key in TS.TOGGLE_KEYS:
            cb = QCheckBox(t(f"src.sat.{key}"))
            cb.setFont(S.ui_font(12))
            cb.setChecked(bool(on_now.get(key, True)))
            cb.toggled.connect(lambda val, k=key: self._core.set_sat_source(k, val))
            v.addWidget(cb)
            self.sat_checks[key] = cb
        return box

    def _changed(self, key: str, val: int):
        SRC.set_value(self._core.cfg, key, val)
        self._core.apply_intervals()

    def _refresh(self, key: str):
        self.status[key].setText(t("src.busy"))
        self.status[key].setStyleSheet(f"color: {S.TEXT_2}; background: transparent;")
        self._core.refresh_source(key)

    def _reset(self):
        SRC.reset(self._core.cfg)
        for k, sp in self.spins.items():
            sp.blockSignals(True)
            sp.setValue(int(SRC.value(self._core.cfg, k)))
            sp.blockSignals(False)
        self._core.apply_intervals()

    def sync(self):
        """Waarden opnieuw uit de instellingen (b.v. na Sluiten zonder opslaan)."""
        on_now = getattr(self._core.cfg, "sat_sources", None) or {}
        for k, cb in getattr(self, "sat_checks", {}).items():
            cb.blockSignals(True)
            cb.setChecked(bool(on_now.get(k, True)))
            cb.blockSignals(False)
        for k, sp in self.spins.items():
            sp.blockSignals(True)
            sp.setValue(int(SRC.value(self._core.cfg, k)))
            sp.blockSignals(False)

    def _show_status(self, key: str):
        lb = self.status.get(key)
        if lb is None:
            return
        if key == "lightning" and not getattr(self._core.cfg, "show_lightning", False):
            lb.setText(t("src.off_short"))                 # onweerdetectie staat uit: geen fout
            lb.setToolTip(t("src.lightning_off"))
            lb.setStyleSheet(f"color: {S.MUTED}; background: transparent;")
            return
        st = self._core.source_status.get(key)
        if st is None:
            once = SRC.BY_KEY[key].kind == "once"
            lb.setText(t("src.local") if once else "—")
            lb.setStyleSheet(f"color: {S.MUTED}; background: transparent;")
            return
        ts, ok = st
        when = _dt.datetime.fromtimestamp(ts, _dt.timezone.utc)
        lb.setText(f"{QT.hm(when)}  {'✓' if ok else '✗'}")
        lb.setStyleSheet(f"color: {S.GREEN if ok else S.RED}; background: transparent;")
        lb.setToolTip(t("src.ok_tip" if ok else "src.fail_tip",
                        when=QT.fmt(when, '%d-%m %H:%M:%S') + ' ' + QT.zone_label(when)))
