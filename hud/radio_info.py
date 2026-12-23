"""
HAMIOS 6 — Console › Radio info: everything the radio tells over CAT, per category.

Opens as a sheet (like the CAT log). Reading takes a few seconds (one CAT command per value),
so it runs in a thread. While the sheet is open it reads again by itself, EVERY_S after the previous
reading; the values change in place. What the radio does not answer is not shown.
"""

from __future__ import annotations

import threading

from PySide6.QtCore import Qt, QTimer, Signal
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


EVERY_S = 3            # pause between two readings
MISS_MAX = 3           # a value that stays away this many readings disappears


def _show_value(lb, val: str):
    on = val in ("on", "TX", "TX (CAT)", "tuning")
    col = S.GREEN if on else (S.MUTED if val == "off" else S.TEXT)
    lb.setText(_tr("radio.v", val))
    lb.setStyleSheet(f"color: {col}; background: transparent;")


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
        self.values = {}
        for i, (lab, val) in enumerate(rows):
            g.addWidget(label(_tr("radio.lab", lab), S.ui_font(12), S.TEXT_2), i, 0)
            lb = label("", S.mono_font(12, QFont.Weight.DemiBold))
            _show_value(lb, val)
            g.addWidget(lb, i, 1, Qt.AlignmentFlag.AlignRight)
            self.values[lab] = lb
        v.addLayout(g)
        v.addStretch(1)


class RadioInfo(QWidget):
    _done = Signal(object, str)          # result (list | None), error text

    COLS = 3

    def __init__(self, cat_iface, parent=None):
        super().__init__(parent)
        self._cat = cat_iface
        self._busy = False
        self._cards: dict = {}               # category → _Card
        self._miss = 0
        self._auto = QTimer(self)
        self._auto.setSingleShot(True)
        self._auto.setInterval(EVERY_S * 1000)
        self._auto.timeout.connect(self._again)
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(10)
        head = QHBoxLayout()
        self.status = label("", S.ui_font(12), S.MUTED)
        self.status.setWordWrap(True)
        head.addWidget(self.status, 1)
        self.refresh_btn = QPushButton(t("radio.refresh"))
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(lambda: self.refresh())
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

    def _again(self):
        if self.isVisible():
            self.refresh(quiet=bool(self._cards))
        else:
            self._auto.start()

    def refresh(self, quiet: bool = False):
        """quiet: the automatic reading; the shown values and the text above them stay until it is done."""
        if self._busy:
            return
        self._auto.start()                   # also without a radio: it may come back
        if self._cat is None or not getattr(self._cat, "connected", False):
            self.status.setText(t("radio.no_cat"))
            self.status.setStyleSheet(f"color: {S.AMBER}; background: transparent;")
            return
        self._busy = True
        self._auto.stop()
        if not quiet:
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
        self._auto.start()
        if err:
            self.status.setText(t("radio.error", err=err))
            self.status.setStyleSheet(f"color: {S.RED}; background: transparent;")
            return
        if not res:
            self.status.setText(t("radio.none"))
            self.status.setStyleSheet(f"color: {S.AMBER}; background: transparent;")
            return
        import datetime as dt

        from modules import qtime as QT
        now = QT.local(dt.datetime.now(dt.timezone.utc))
        n = sum(len(rows) for _c, rows in res)
        self.status.setText(t("radio.count", n=n) + " · " + t("radio.auto", at=f"{now:%H:%M:%S}", s=EVERY_S))
        self.status.setStyleSheet(f"color: {S.MUTED}; background: transparent;")
        if self._update(res):
            return
        bar = self.area.verticalScrollBar()
        pos = bar.value()
        self.setUpdatesEnabled(False)
        try:
            self._rebuild(res)
        finally:
            self.setUpdatesEnabled(True)
        QTimer.singleShot(0, self, lambda: bar.setValue(pos))

    def _update(self, res) -> bool:
        """New values in the cards that are there. False: other values than before, so build them again
        (a value that is missing just once keeps its place: the radio sometimes skips an answer)."""
        old = {(c, lab) for c, card in self._cards.items() for lab in card.values}
        new = {(c, lab): val for c, rows in res for lab, val in rows}
        if not old or set(new) - old:
            return False
        self._miss = self._miss + 1 if old - set(new) else 0
        if self._miss >= MISS_MAX:
            return False
        for (c, lab), val in new.items():
            _show_value(self._cards[c].values[lab], val)
        return True

    def _rebuild(self, res):
        self._miss = 0
        self._cards = {}
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        for i, (cat, rows) in enumerate(res):
            self._cards[cat] = card = _Card(cat, rows)
            self.grid.addWidget(card, i // self.COLS, i % self.COLS)
        for c in range(self.COLS):
            self.grid.setColumnStretch(c, 1)
        self.grid.setRowStretch(len(res) // self.COLS + 1, 1)
