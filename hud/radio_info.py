"""
HAMIOS 6 — Console › Radio info: everything the radio tells over CAT, per category.

Opens as a sheet (like the CAT log). Reading takes a few seconds (one CAT command per value),
so it runs in a thread; Refresh reads again. What the radio does not answer is not shown.
"""

from __future__ import annotations

import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from . import style as S
from .glass import caps_label, label
from .strings import t


def _tr(prefix: str, key: str) -> str:
    k = f"{prefix}.{key}"
    v = t(k)
    return key if v == k else v


class _Card(QWidget):
    def __init__(self, cat: str, rows: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setObjectName("rcard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#rcard { background: rgba(255,255,255,0.04);"
                           " border: 1px solid rgba(255,255,255,0.08); border-radius: 10px; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 12)
        v.setSpacing(4)
        v.addWidget(caps_label(_tr("radio.cat", cat)))
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(3)
        for i, (lab, val) in enumerate(rows):
            g.addWidget(label(_tr("radio.lab", lab), S.ui_font(12), S.TEXT_2), i, 0)
            on = val in ("on", "TX", "TX (CAT)", "tuning")
            col = S.GREEN if on else (S.MUTED if val == "off" else S.TEXT)
            g.addWidget(label(_tr("radio.v", val), S.mono_font(12, QFont.Weight.DemiBold), col), i, 1,
                        Qt.AlignmentFlag.AlignRight)
        v.addLayout(g)
        v.addStretch(1)


class RadioInfo(QWidget):
    _done = Signal(object, str)          # result (list | None), error text

    COLS = 3

    def __init__(self, cat_iface, parent=None):
        super().__init__(parent)
        self._cat = cat_iface
        self._busy = False
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(10)
        head = QHBoxLayout()
        self.status = label("", S.ui_font(12), S.MUTED)
        self.status.setWordWrap(True)
        head.addWidget(self.status, 1)
        self.refresh_btn = QPushButton(t("radio.refresh"))
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(self.refresh)
        head.addWidget(self.refresh_btn)
        v.addLayout(head)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QScrollArea.Shape.NoFrame)
        self.area.setStyleSheet("QScrollArea { background: transparent; }")
        self.body = QWidget()
        self.body.setStyleSheet("background: transparent;")
        self.grid = QGridLayout(self.body)
        self.grid.setSpacing(10)
        self.area.setWidget(self.body)
        v.addWidget(self.area, 1)
        self._done.connect(self._show)
        self.refresh()

    def refresh(self):
        if self._busy:
            return
        if self._cat is None or not getattr(self._cat, "connected", False):
            self.status.setText(t("radio.no_cat"))
            self.status.setStyleSheet(f"color: {S.AMBER}; background: transparent;")
            return
        self._busy = True
        self.refresh_btn.setEnabled(False)
        self.status.setText(t("radio.reading"))
        self.status.setStyleSheet(f"color: {S.MUTED}; background: transparent;")
        emit = self._done.emit

        def work():
            try:
                emit(self._cat.read_status(), "")
            except Exception as e:                  # a radio that stops answering must not hang the sheet
                emit(None, str(e) or type(e).__name__)
        threading.Thread(target=work, daemon=True, name="radio-info").start()

    def _show(self, res, err: str):
        self._busy = False
        try:
            self.refresh_btn.setEnabled(True)
        except RuntimeError:                       # sheet closed meanwhile
            return
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        if err:
            self.status.setText(t("radio.error", err=err))
            self.status.setStyleSheet(f"color: {S.RED}; background: transparent;")
            return
        if not res:
            self.status.setText(t("radio.none"))
            self.status.setStyleSheet(f"color: {S.AMBER}; background: transparent;")
            return
        n = sum(len(rows) for _c, rows in res)
        self.status.setText(t("radio.count", n=n))
        for i, (cat, rows) in enumerate(res):
            self.grid.addWidget(_Card(cat, rows), i // self.COLS, i % self.COLS)
        for c in range(self.COLS):
            self.grid.setColumnStretch(c, 1)
        self.grid.setRowStretch(len(res) // self.COLS + 1, 1)
