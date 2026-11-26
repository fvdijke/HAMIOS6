"""
HAMIOS 6 — Help als glazen blad (zelfde opbouw als Instellingen).

Links zoeken en de onderwerpen per categorie, rechts de tekst. Inhoud uit
hud/help6.py: eerst de HAMIOS 6-hoofdstukken, dan de v5-onderwerpen over data
en model. Zoeken gaat door titels én tekst.
"""

from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QTextBrowser,
                               QVBoxLayout, QWidget)

from modules.i18n import get_language

from . import help6
from . import style as S
from .glass import GlassPanel, IconButton, icon, label
from .strings import t

_CSS = f"""
body {{ color: {S.TEXT_2}; font-size: 14px; line-height: 150%; }}
h3 {{ color: {S.TEXT}; font-size: 22px; margin: 0 0 10px 0; }}
h4 {{ color: {S.ACCENT}; font-size: 15px; margin: 16px 0 6px 0; }}
b {{ color: {S.TEXT}; }}
i {{ color: {S.CYAN_LIGHT}; font-style: normal; }}
code {{ color: {S.AMBER}; }}
a {{ color: {S.CYAN}; }}
li {{ margin-bottom: 4px; }}
table {{ border-collapse: collapse; }}
td, th {{ padding: 3px 10px 3px 0; }}
th {{ color: {S.MUTED}; text-align: left; }}
"""

_TAG = re.compile(r"<[^>]+>")


class HelpScreen(GlassPanel):
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)                        # HUD-glas, zoals de andere panelen
        self.topics: list = []
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        nav = QWidget()
        nav.setFixedWidth(300)
        nav.setObjectName("hnav")
        nav.setStyleSheet("QWidget#hnav { background: transparent; border-right: 1px solid rgba(255,255,255,0.07); }")
        nv = QVBoxLayout(nav)
        nv.setContentsMargins(14, 18, 10, 14)
        nv.setSpacing(8)
        nv.addWidget(label(t("menu.help"), S.display_font(20), S.TEXT))
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("help.find"))
        self.search.setClearButtonEnabled(True)
        self.search.setStyleSheet(
            f"QLineEdit {{ background: rgba(255,255,255,0.05); color: {S.TEXT}; border: 1px solid"
            f" rgba(255,255,255,0.12); border-radius: 8px; padding: 6px 8px; font-size: 13px; }}"
            f"QLineEdit:focus {{ border-color: {S.ACCENT}; }}")
        self.search.textChanged.connect(self._filter)
        nv.addWidget(self.search)
        self.list = QListWidget()
        self.list.setStyleSheet(
            f"QListWidget {{ background: transparent; border: none; color: {S.TEXT_2}; font-size: 13px; outline: none; }}"
            f"QListWidget::item {{ padding: 6px 8px; border-radius: 8px; }}"
            f"QListWidget::item:selected {{ background: rgba(255,154,31,0.14); color: {S.ACCENT}; }}"
            f"QListWidget::item:hover:!selected {{ background: rgba(255,255,255,0.05); }}"
            f"QScrollBar:vertical {{ width: 8px; background: transparent; }}"
            f"QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.18); border-radius: 4px; }}"
            f"QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}")
        self.list.currentItemChanged.connect(self._show)
        nv.addWidget(self.list, 1)
        row.addWidget(nav)

        right = QVBoxLayout()
        right.setContentsMargins(26, 14, 16, 14)
        head = QHBoxLayout()
        head.addStretch(1)
        close = IconButton(icon("close"), t("set6.close"), size=36)
        close.clicked.connect(self.close_sheet)
        head.addWidget(close)
        right.addLayout(head)
        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(True)
        self.text.document().setDefaultStyleSheet(_CSS)
        self.text.setStyleSheet(f"QTextBrowser {{ background: transparent; border: none; color: {S.TEXT_2};"
                                f" font-size: 14px; }}"
                                "QScrollBar:vertical { width: 8px; background: transparent; }"
                                "QScrollBar::handle:vertical { background: rgba(255,255,255,0.18);"
                                " border-radius: 4px; }"
                                "QScrollBar::add-line, QScrollBar::sub-line { height: 0; }")
        self.text.viewport().setAutoFillBackground(False)
        right.addWidget(self.text, 1)
        from .help6 import help_img_dir
        self.text.setSearchPaths([help_img_dir()])       # afbeeldingen: help_img/<taal>/<naam>.jpg
        self._shown = None
        row.addLayout(right, 1)
        self.hide()

    # ── openen / sluiten ──────────────────────────────────────────────────────
    def open_sheet(self, topic: str | None = None):
        self.topics = help6.topics(get_language())
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._populate_all(self.topics)
        if topic:
            for i in range(self.list.count()):
                it = self.list.item(i)
                if it.data(Qt.ItemDataRole.UserRole) is not None and \
                        self.topics[it.data(Qt.ItemDataRole.UserRole)][1] == topic:
                    self.list.setCurrentItem(it)
                    break
        self.show()
        self.raise_()

    def close_sheet(self):
        if not self.isHidden():
            self.hide()
            self.closed.emit()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.close_sheet()
        else:
            super().keyPressEvent(ev)

    # ── lijst ─────────────────────────────────────────────────────────────────
    def _populate(self, idx_list):
        self.list.blockSignals(True)
        self.list.clear()
        last_cat = None
        first = None
        for i, (cat, title, _html) in idx_list:
            if cat != last_cat:
                head = QListWidgetItem(cat.upper())
                head.setFlags(Qt.ItemFlag.NoItemFlags)
                head.setForeground(QColor(S.MUTED))
                f = S.ui_font(11)
                f.setLetterSpacing(f.SpacingType.AbsoluteSpacing, 1.0)
                head.setFont(f)
                self.list.addItem(head)
                last_cat = cat
            it = QListWidgetItem("   " + title)
            it.setData(Qt.ItemDataRole.UserRole, i)
            self.list.addItem(it)
            first = first or it
        self.list.blockSignals(False)
        if first is not None:
            self.list.setCurrentItem(first)
        else:
            self.text.setHtml(f"<p>{t('help.none')}</p>")

    def _populate_all(self, topics):
        self._populate(list(enumerate(topics)))

    def _filter(self, text: str):
        q = text.strip().lower()
        if not q:
            self._populate_all(self.topics)
            return
        hits = [(i, tp) for i, tp in enumerate(self.topics)
                if q in tp[1].lower() or q in _TAG.sub(" ", tp[2]).lower()]
        self._populate([(i, tp) for i, tp in hits])

    def _show(self, cur, _prev=None):
        if cur is None:
            return
        i = cur.data(Qt.ItemDataRole.UserRole)
        if i is None:
            return
        self._shown = i
        self.text.setHtml(self._fit_images(self.topics[i][2]))
        self.text.verticalScrollBar().setValue(0)

    def _fit_images(self, html: str) -> str:
        """Afbeeldingen zo breed als het tekstvlak (max. de opgeslagen breedte)."""
        import re
        w = max(320, min(1100, self.text.viewport().width() - 24))
        return re.sub(r"(<img [^>]*width=')\d+(')", lambda m: f"{m.group(1)}{w}{m.group(2)}", html)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if getattr(self, "_shown", None) is not None and "<img" in self.topics[self._shown][2]:
            pos = self.text.verticalScrollBar().value()
            self.text.setHtml(self._fit_images(self.topics[self._shown][2]))
            self.text.verticalScrollBar().setValue(pos)
