"""
HAMIOS 6 — kaartje met een kort nieuwsbericht (modules/news.py), midden boven de knoppenbalk.

Elk bericht komt één keer: zodra het echt in beeld is, wordt dat onthouden (cfg.news_seen)
en verschijnt het niet meer, ook niet na een herstart (teruglezen: bel › Nieuws, NewsList). Het blijft wel staan tot de gebruiker
het wegklikt. Meer berichten: na het wegklikken komt het volgende.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import style as S
from .glass import GlassPanel, IconButton, IconMark, icon, label
from .strings import t

WIDTH = 520


class NewsCard(GlassPanel):
    shown = Signal(object)           # het bericht dat nu in beeld is
    resized = Signal()

    def __init__(self, parent=None):
        super().__init__(parent, fill=QColor(12, 19, 26))        # dicht: er staat vaak een paneel onder
        self._queue: list = []
        if parent is not None:                                   # altijd voorop, wat er ook naar voren komt
            parent.installEventFilter(self)
            for w in parent.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
                if w is not self:
                    w.installEventFilter(self)
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 12, 10, 12)
        h.setSpacing(12)
        h.addWidget(IconMark("bell", 18, S.ACCENT), 0, Qt.AlignmentFlag.AlignTop)
        v = QVBoxLayout()
        v.setSpacing(4)
        self.title = label("", S.ui_font(14, QFont.Weight.DemiBold), S.TEXT)
        self.text = label("", S.ui_font(13), S.TEXT_2)
        for lb in (self.title, self.text):
            lb.setTextFormat(Qt.TextFormat.PlainText)        # tekst van internet: nooit als HTML
            lb.setWordWrap(True)
            v.addWidget(lb)
        self.more = QPushButton(t("news.more"))
        self.more.setFont(S.ui_font(13, QFont.Weight.DemiBold))
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.setStyleSheet(link_css(S.ACCENT))
        self.more.clicked.connect(self._open)
        v.addWidget(self.more, 0, Qt.AlignmentFlag.AlignLeft)
        h.addLayout(v, 1)
        self.close_btn = IconButton(icon("close"), t("news.close"), size=30)
        self.close_btn.clicked.connect(self._dismiss)
        h.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignTop)
        self.hide()

    def set_news(self, items: list):
        """Nieuwe berichten erbij; wat er al staat, blijft staan tot het weggeklikt is."""
        have = {n.id for n in self._queue}
        add = [n for n in items if n.id not in have]
        first = not self._queue
        self._queue += add
        if first and add:
            self._show_first()

    def eventFilter(self, obj, ev):
        kind = ev.type()
        if kind == QEvent.Type.ChildAdded and obj is self.parent():
            w = ev.child()
            if w.isWidgetType() and w is not self:
                w.installEventFilter(self)
        elif kind in (QEvent.Type.ZOrderChange, QEvent.Type.Show) and obj is not self and not self.isHidden():
            self.raise_()
        return False

    def showEvent(self, ev):
        super().showEvent(ev)
        self._report()

    def _report(self):
        if self._queue and self.isVisible():             # venster nog dicht: pas melden als het opengaat
            self.shown.emit(self._queue[0])

    def _show_first(self):
        if self._queue:
            from modules.i18n import get_language
            title, text = self._queue[0].in_lang(get_language())
            self.title.setText(title)
            self.text.setText(text)
            self.more.setVisible(bool(self._queue[0].link))
            self.raise_()
        self.setVisible(bool(self._queue))
        self.resized.emit()
        self._report()

    def place(self, x_mid: int, bottom: int, max_w: int):
        w = min(WIDTH, max_w)
        h = self.layout().totalHeightForWidth(w)
        self.setGeometry(x_mid - w // 2, bottom - h, w, h)

    def _dismiss(self):
        if self._queue:
            self._queue.pop(0)
        self._show_first()

    def _open(self):
        if self._queue:
            open_link(self._queue[0].link)


class NewsList(QScrollArea):
    """Bel › Nieuws: eerdere berichten teruglezen of definitief verwijderen."""

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }")
        core.news_changed.connect(self.rebuild)
        self.rebuild()

    def rebuild(self):
        from modules import news
        from modules.i18n import get_language
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 4, 0)
        v.setSpacing(6)
        self.items = news.archive()
        self.delete_btns = []
        if not self.items:
            v.addWidget(label(t("news.none"), S.ui_font(13), S.MUTED))
        for n in self.items:
            title, text = n.in_lang(get_language())
            f = GlassPanel(radius=10)
            fv = QVBoxLayout(f)
            fv.setContentsMargins(12, 9, 12, 9)
            fv.setSpacing(4)
            head = QHBoxLayout()
            tl = label(title, S.ui_font(13, QFont.Weight.DemiBold), S.TEXT)
            head.addWidget(tl, 1)
            head.addWidget(label(n.shown, S.mono_font(11), S.MUTED), 0, Qt.AlignmentFlag.AlignTop)
            fv.addLayout(head)
            bl = label(text, S.ui_font(13), S.TEXT_2)
            for lb in (tl, bl):
                lb.setTextFormat(Qt.TextFormat.PlainText)
                lb.setWordWrap(True)
            fv.addWidget(bl)
            foot = QHBoxLayout()
            if n.link:
                more = QPushButton(t("news.more"))
                more.setStyleSheet(link_css(S.ACCENT))
                more.clicked.connect(lambda _=False, u=n.link: open_link(u))
                foot.addWidget(more)
            foot.addStretch(1)
            d = QPushButton(t("news.delete"))
            d.setStyleSheet(link_css(S.MUTED))
            d.clicked.connect(lambda _=False, b=d, i=n.id: self._delete(b, i))
            foot.addWidget(d)
            self.delete_btns.append(d)
            for b in f.findChildren(QPushButton):
                b.setFont(S.ui_font(12, QFont.Weight.DemiBold))
                b.setCursor(Qt.CursorShape.PointingHandCursor)
            fv.addLayout(foot)
            v.addWidget(f)
        v.addStretch(1)
        self.setWidget(box)
        self.viewport().setStyleSheet("background: transparent;")

    def _delete(self, btn, news_id: str):
        if btn.text() != t("news.delete_sure"):          # eerst vragen: weg is weg
            btn.setText(t("news.delete_sure"))
            btn.setStyleSheet(link_css(S.RED))
            return
        QTimer.singleShot(0, self, lambda: self._core.forget_news(news_id))    # na de klik: de knop verdwijnt mee


def link_css(color: str) -> str:
    return (f"QPushButton {{ color: {color}; background: transparent; border: none; padding: 2px 0;"
            " text-align: left; } QPushButton:hover { text-decoration: underline; }")


def open_link(url: str):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    if url:
        QDesktopServices.openUrl(QUrl(url))
