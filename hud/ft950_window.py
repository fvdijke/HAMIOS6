"""
HAMIOS 6 — FT-950 window: the radio's front panel, working the real radio over CAT.

A window of its own (it can go to a second screen). The picture is drawn in hud/ft950_draw.py, what
the keys do is in modules/ft950.py. It uses HAMIOS' running CAT connection; no second program or port.

Click = press, hold = the key's second function, drag round or scroll on a knob = turn.
Keyboard: arrows and Page Up/Down tune, figures type a frequency after ENT, Esc cancels.

Nothing here transmits until "Allow transmit" is ticked; it is off every time the window opens.
Closing the window (or HAMIOS, or CAT) ends a transmission that was started here.
"""

from __future__ import annotations

import math
import re

from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLineEdit, QPushButton, QSpinBox,
                               QToolTip, QVBoxLayout, QWidget)

from modules import ft950 as F

from . import ft950_draw as D
from . import style as S
from .checks import CHECK_QSS
from .glass import IconButton, icon, label
from .strings import t

GEOM = "Ft950Window"
# the glass of the panels, a bit denser: behind this window is the desktop, not the dark map
GLASS = QColor(S.GLASS_FILL.red(), S.GLASS_FILL.green(), S.GLASS_FILL.blue(), 218)
HOLD_MS = 900
WHEEL_DEG = {"DIAL": 9.0, "SELECT": 9.0, "SUB": 9.0}          # one notch; the level knobs: 14°
TIPS = {"A>M": "store", "TUNE": "tune", "AGC": "agc", "NB": "nb", "POWER": "power", "TXW": "txw",
        "\u00b5-TUNE": "utune", "C.S": "cs", "MENU": "menu", "GRP": "grp", "ENT": "ent", "MOX": "tx",
        "VOX": "tx", "SELECT": "select", "SUB": "sub", "BAND": "sub", "MHz": "sub", "MCH": "sub"}


class _Bridge(QObject):
    """Session thread → GUI thread."""
    event = Signal(str, object)


class Ft950Panel(QWidget):
    """The picture and the mouse; asks its window for what a key does."""

    def __init__(self, control: F.Ft950Control, on_key, parent=None):
        super().__init__(parent)
        self.c = control
        self._on_key = on_key                   # (what, name): "press" / "hold" / "down" / "up"
        self.setMinimumSize(720, 270)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.art = {k.name: D.KnobArt(k) for k in D.KNOBS}
        self.angle = {"DIAL": 0.0, "SELECT": 0.0, "SUB": 0.0}
        self._static: QPixmap | None = None
        self._static_key = None
        self._disp = None
        self._disp_key = None
        self._down: D.Part | None = None
        self._held = False
        self._last = 0.0
        self._hold = QTimer(self)
        self._hold.setSingleShot(True)
        self._hold.timeout.connect(self._on_hold)
        self._seen = self._look()

    # geometry --------------------------------------------------------------------
    def _place(self) -> tuple[float, float, float]:
        """(scale, x, y) of the panel in the widget."""
        m = 10
        k = min((self.width() - 2 * m) / D.W, (self.height() - 2 * m) / D.TOTAL_H)
        k = max(k, .05)
        return k, (self.width() - D.W * k) / 2, (self.height() - D.TOTAL_H * k) / 2

    def _units(self, pos) -> tuple[float, float]:
        k, x, y = self._place()
        return (pos.x() - x) / k, (pos.y() - y) / k

    def _area(self, r: QRectF):
        k, x, y = self._place()
        return QRectF(x + r.x() * k, y + r.y() * k, r.width() * k, r.height() * k).toAlignedRect()

    def centre(self, name: str) -> QPointF:
        """Middle of a key or knob in widget pixels (tests)."""
        k, x, y = self._place()
        q = D.BY_NAME[name]
        return QPointF(x + q.x * k, y + q.y * k)

    # state → picture ---------------------------------------------------------------
    def lamps(self) -> set:
        """Lit keys: the function is on (AGC and R.FLT: something else than automatic). Keys that only
        do something once (METER, CLEAR, GRP) light while pressed, see paintEvent."""
        st = self.c.st
        if not st["on"]:
            return set()
        on = {"POWER", {"shift": "SHIFT", "width": "WIDTH", "cont": "CONT", "notch": "NOTCH"}[self.c.sel],
              "B RX" if st["fr"] >= 4 else "A RX", "B TX" if st["ft"] else "A TX"}
        agc_auto = st["agc"] >= 4
        on.update(name for name, lit in (
            ("MOX", st["mox"] or st["tx"]), ("VOX", st["vox"]), ("MONI", st["moni"]), ("PROC", st["proc"]),
            ("SPOT", st["spot"]), ("BK-IN", st["bkin"]), ("KEYER", st["keyer"]), ("AGC", not agc_auto),
            ("CONT", st["cont"]), ("NOTCH", st["notch"]), ("ATT", st["att"]), ("IPO", st["ipo"] == 0),
            ("R.FLT", st["rflt"] in (1, 2, 3)), ("NB", st["nb"]), ("RX CLAR", st["rx_clar"]),
            ("TX CLAR", st["tx_clar"])) if lit)
        if self.c.sub:
            on.add({"band": "BAND", "mhz": "MHz", "mch": "MCH"}[self.c.sub])
        return on

    def knob_angle(self, name: str) -> float:
        if name in F.LEVELS:
            return -140 + 280 * self.c.level(name)
        return self.angle[name]

    def _look(self) -> dict:
        lit = self.lamps()
        d = {k.name: k.name in lit for k in D.KEYS if k.lamp or k.name == "POWER"}
        d.update({k.name: self.knob_angle(k.name) for k in D.KNOBS})
        return d

    def _display_key(self):
        return (tuple(self.c.st.values()), self.c.sub, self.c.entry)

    def refresh(self):
        """Repaint only what changed."""
        now = self._look()
        for name, v in now.items():
            if v != self._seen.get(name):
                self.update(self._area(D.BY_NAME[name].bounds().adjusted(-12, -12, 12, 12)))
        self._seen = now
        if self._disp_key is None or self._disp_key[0] != self._display_key():
            self.update(self._area(D.GLASS))

    def paintEvent(self, ev):
        k, x, y = self._place()
        dpr = self.devicePixelRatioF()
        p = QPainter(self)
        key = (self.width(), self.height(), dpr)
        if self._static is None or self._static_key != key:
            self._static_key = key
            self._static = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
            self._static.setDevicePixelRatio(dpr)
            self._static.fill(Qt.GlobalColor.transparent)
            w = QPainter(self._static)
            w.setRenderHint(QPainter.RenderHint.Antialiasing)
            w.translate(x, y)
            w.scale(k, k)
            D.paint_static(w)
            w.end()
        p.drawPixmap(0, 0, self._static)
        dk = (self._display_key(), k * dpr)
        if ev.region().intersects(self._area(D.GLASS)):
            if self._disp_key != dk:
                self._disp, self._disp_key = D.display_image(self.c, k * dpr), dk
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            g = D.GLASS
            p.drawImage(QRectF(x + g.x() * k, y + g.y() * k, g.width() * k, g.height() * k), self._disp)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(x, y)
        p.scale(k, k)
        lit, reg = self.lamps(), ev.region()
        for q in D.KEYS:
            down = q is self._down
            if (down or q.name in lit) and reg.intersects(self._area(q.bounds())):
                D.paint_key(p, q, down, q.name in lit or (down and q.kind == "slot" and self.c.st["on"]))
        for q in D.KNOBS:
            if reg.intersects(self._area(q.bounds())):
                self.art[q.name].paint(p, self.knob_angle(q.name), k * dpr)
        p.end()

    # mouse ------------------------------------------------------------------------
    def _touch(self, q: D.Part):
        self.update(self._area(q.bounds()))

    def _mouse_angle(self, q: D.Part, pos) -> float:
        x, y = self._units(pos)
        return math.degrees(math.atan2(y - q.y, x - q.x))

    def mousePressEvent(self, ev):
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        q = D.part_at(*self._units(ev.position()))
        self._down, self._held = q, False
        if q is None:
            ev.ignore()                         # beside the keys: the window itself (drag it)
            return
        if q.kind == "knob":
            self._last = self._mouse_angle(q, ev.position())
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        self._touch(q)
        if q.name in F.MOMENTARY:
            self._on_key("down", q.name)
        elif q.name in F.HOLD_KEYS:
            self._hold.start(HOLD_MS)

    def _on_hold(self):
        if self._down is not None:
            self._held = True
            self._on_key("hold", self._down.name)

    def mouseMoveEvent(self, ev):
        q = self._down
        if q is not None and q.kind == "knob":
            a = self._mouse_angle(q, ev.position())
            d = (a - self._last + 180) % 360 - 180
            self._last = a
            self.turn(q.name, d)
            return
        if q is None:
            over = D.part_at(*self._units(ev.position()))
            self.setCursor(Qt.CursorShape.ArrowCursor if over is None else Qt.CursorShape.OpenHandCursor
                           if over.kind == "knob" else Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, ev):
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        self._release(D.part_at(*self._units(ev.position())))

    def _release(self, over: D.Part | None):
        q, self._down = self._down, None
        self._hold.stop()
        if q is None:
            return
        self._touch(q)
        if q.kind == "knob":
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        elif q.name in F.MOMENTARY:
            self._on_key("up", q.name)
        elif q is over and not self._held:                 # dragged off the key: not pressed
            self._on_key("press", q.name)

    def let_go(self):
        """Window left or closed while a key was down."""
        self._release(None)

    def wheelEvent(self, ev):
        q = D.part_at(*self._units(ev.position()))
        d = ev.angleDelta().y() or ev.angleDelta().x()
        if q is not None and q.kind == "knob" and d:
            self.turn(q.name, d / 120 * WHEEL_DEG.get(q.name, 14.0))
        ev.accept()

    def turn(self, name: str, deg: float):
        if self.c.turn(name, deg) and name in self.angle:
            self.angle[name] = (self.angle[name] + deg) % 360
        self.refresh()

    def event(self, ev):
        if ev.type() == QEvent.Type.ToolTip:
            q = D.part_at(*self._units(ev.pos()))
            tip = TIPS.get(q.name) if q is not None else None
            if tip:
                QToolTip.showText(ev.globalPos(), t(f"ft950.tip.{tip}"), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(ev)

    def keyPressEvent(self, ev):
        k = ev.key()
        c = self.c
        step = {Qt.Key.Key_Up: 1, Qt.Key.Key_Right: 1, Qt.Key.Key_Down: -1, Qt.Key.Key_Left: -1,
                Qt.Key.Key_PageUp: 10, Qt.Key.Key_PageDown: -10}.get(k)
        ch = ev.text().replace(",", ".")
        if step:
            self.turn("DIAL", step * 1.8 + (.001 if step > 0 else -.001))
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._on_key("press", "ENT")
        elif k == Qt.Key.Key_Escape and c.entry is not None:
            c.entry = None
            self.refresh()
        elif c.entry is not None and k == Qt.Key.Key_Backspace:
            c.entry = c.entry[:-1]
            self.refresh()
        elif c.entry is not None and len(ch) == 1 and ch in "0123456789.":
            self._on_key("press", next(b for b, e in F.ENTRY_KEY.items() if e == ch))
        else:
            super().keyPressEvent(ev)


class MenuDialog(QDialog):
    """[MENU]: read and change a menu item of the radio by its number (CAT command EX)."""
    _got = Signal(object, bool)                  # answer, after writing

    def __init__(self, win: "Ft950Window", nr: int):
        super().__init__(win)
        self._win = win
        self._old = None
        self.setWindowTitle(t("ft950.menu.title"))
        g = QGridLayout(self)
        intro = label(t("ft950.menu.intro"), S.ui_font(12), S.TEXT_2)
        intro.setWordWrap(True)
        g.addWidget(intro, 0, 0, 1, 3)
        g.addWidget(label(t("ft950.menu.nr"), S.ui_font(13), S.TEXT), 1, 0)
        self.nr = QSpinBox()
        self.nr.setRange(1, 199)
        self.nr.setValue(nr)
        g.addWidget(self.nr, 1, 1)
        self.read_btn = QPushButton(t("ft950.menu.read"))
        g.addWidget(self.read_btn, 1, 2)
        g.addWidget(label(t("ft950.menu.value"), S.ui_font(13), S.TEXT), 2, 0)
        self.value = QLineEdit()
        g.addWidget(self.value, 2, 1)
        self.write_btn = QPushButton(t("ft950.menu.write"))
        g.addWidget(self.write_btn, 2, 2)
        self.info = label("", S.ui_font(12), S.MUTED)
        self.info.setWordWrap(True)
        self.info.setMinimumHeight(34)
        g.addWidget(self.info, 3, 0, 1, 2)
        self.cs_btn = QPushButton(t("ft950.menu.cs"))
        self.cs_btn.setToolTip(t("ft950.tip.cs"))
        g.addWidget(self.cs_btn, 3, 2)
        self.read_btn.clicked.connect(self.read)
        self.write_btn.clicked.connect(self.write)
        self.cs_btn.clicked.connect(self._set_cs)
        self.nr.valueChanged.connect(self._new_nr)
        self._got.connect(self._show)
        self.setStyleSheet(f"QDialog {{ background: #151c26; }} QLineEdit, QSpinBox {{ color: {S.TEXT};"
                           " background: #0b1017; border: 1px solid rgba(255,255,255,0.2); border-radius: 6px;"
                           " padding: 4px 6px; min-width: 110px; }" + BTN_QSS)
        self._new_nr()
        self.read()

    def _new_nr(self):
        self._old = None                         # a value belongs to the number it was read from
        self.value.clear()
        self.value.setEnabled(False)
        self.write_btn.setEnabled(False)
        self.info.setText("")

    def read(self):
        nr = self.nr.value()
        self._win.session.ask([], f"EX{nr:03d};", lambda a, n=nr: self._answer(n, a, False))

    def _answer(self, nr, a, written):
        try:
            self._got.emit((nr, a), written)
        except RuntimeError:                     # window closed meanwhile
            pass

    def write(self):
        v = self.value.text().strip()
        # the radio wants exactly as many characters as it gave
        if self._old is None or not re.fullmatch(r"[+-]?\d+", v) or (v[0] in "+-") != (self._old[0] in "+-") \
                or len(v) > len(self._old):
            self.info.setText(t("ft950.menu.bad", old=self._old or "—"))
            return
        sign, digits = (v[0], v[1:]) if v[0] in "+-" else ("", v)
        v = sign + digits.zfill(len(self._old) - len(sign))
        nr = self.nr.value()
        self._win.session.ask([f"EX{nr:03d}{v};"], f"EX{nr:03d};", lambda a, n=nr: self._answer(n, a, True))

    def _show(self, got, written: bool):
        nr, a = got
        if nr != self.nr.value():
            return
        ok = bool(a)
        self._old = a if ok else None
        self.value.setEnabled(ok)
        self.write_btn.setEnabled(ok)
        self.value.setText(a or "")
        self.info.setText(t("ft950.menu.none") if not ok else t("ft950.menu.now" if written else "ft950.menu.is", v=a))

    def _set_cs(self):
        self._win.cfg.ft950_cs_menu = self.nr.value()
        self.info.setText(t("ft950.menu.cs_set", nr=self.nr.value()))


BTN_QSS = (f"QPushButton {{ color: {S.TEXT}; background: rgba(255,255,255,0.08);"
           " border: 1px solid rgba(255,255,255,0.18); border-radius: 7px; padding: 5px 12px; }"
           f"QPushButton:hover {{ background: rgba(255,255,255,0.15); }} QPushButton:disabled {{ color: {S.MUTED}; }}")


class Ft950Window(QWidget):
    """Dark glass like the panels of HAMIOS, with the desktop shining through. That needs a window
    without the frame of the system (Windows): the header, moving and resizing are done here."""
    EDGE = 9

    def __init__(self, cfg, cat, parent=None):
        W = Qt.WindowType
        super().__init__(parent, W.Window | W.FramelessWindowHint | W.WindowSystemMenuHint
                         | W.WindowMinimizeButtonHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self._resize = None                      # (edges, mouse, geometry) while resizing without the system
        self.cfg, self.cat = cfg, cat
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)   # HAMIOS itself decides when to stop
        self.setStyleSheet(BTN_QSS + CHECK_QSS)
        self.setWindowTitle(t("ft950.title"))
        self._model = None
        self._bridge = _Bridge(self)
        self._bridge.event.connect(self._on_event)
        self._gen = 0
        self.session = self._new_session()
        self.control = F.Ft950Control(lambda cmd: self.session.put(cmd), self._notice)
        v = QVBoxLayout(self)
        e = self.EDGE
        v.setContentsMargins(e, e, e, e + 3)
        v.setSpacing(2)
        head = QHBoxLayout()
        head.setContentsMargins(11, 0, 5, 0)
        head.setSpacing(8)
        self.title = label(t("ft950.button"), S.ui_font(15, QFont.Weight.DemiBold), S.TEXT)
        head.addWidget(self.title, 1)
        self.min_btn = IconButton(icon("minimize"), t("ft950.minimize"), 30)
        self.min_btn.clicked.connect(self.showMinimized)
        self.close_btn = IconButton(icon("close"), t("ft950.close"), 30)
        self.close_btn.clicked.connect(self.close)
        for b in (self.min_btn, self.close_btn):
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            head.addWidget(b)
        v.addLayout(head)
        self.panel = Ft950Panel(self.control, self._key)
        v.addWidget(self.panel, 1)
        row = QHBoxLayout()
        row.setContentsMargins(11, 0, 11, 0)
        row.setSpacing(16)
        self.status = label("", S.ui_font(13), S.TEXT)
        self.status.setMinimumWidth(120)
        row.addWidget(self.status, 1)
        self.tx_box = QCheckBox(t("ft950.allow_tx"))
        self.tx_box.setToolTip(t("ft950.allow_tx_tip"))
        self.tx_box.setStyleSheet(f"QCheckBox {{ color: {S.TEXT}; background: transparent; spacing: 7px; }}")
        self.tx_box.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.tx_box.toggled.connect(self._allow_tx)
        row.addWidget(self.tx_box)
        v.addLayout(row)
        for w in (self.title, self.status):
            w.setCursor(Qt.CursorShape.ArrowCursor)         # not the resize cursor of the edge
        self._say_until = QTimer(self)
        self._say_until.setSingleShot(True)
        self._say_until.timeout.connect(self._show_state)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._show_state)
        g = (getattr(cfg, "dialog_geometries", None) or {}).get(GEOM)
        if g and len(g) == 4:
            self._fit(*g)
        else:
            self.resize(1240, 550)
        self._show_state()

    def _fit(self, x, y, w, h):
        """Saved place, but only on a screen that is still there."""
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QGuiApplication
        self.resize(w, h)
        if QGuiApplication.screenAt(QPoint(x + w // 2, y + 20)) is not None:
            self.move(x, y)

    # glass, moving and resizing ------------------------------------------------------
    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        r = 0 if self.isMaximized() else S.RADIUS
        path.addRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), r, r)
        p.fillPath(path, GLASS)
        p.setPen(QPen(S.GLASS_STROKE, 1))
        p.drawPath(path)

    def edges(self, pos) -> Qt.Edge:
        """The edge or corner under the mouse; none when maximised."""
        e, out = self.EDGE, Qt.Edge(0)
        if self.isMaximized():
            return out
        if pos.x() < e:
            out |= Qt.Edge.LeftEdge
        elif pos.x() >= self.width() - e:
            out |= Qt.Edge.RightEdge
        if pos.y() < e:
            out |= Qt.Edge.TopEdge
        elif pos.y() >= self.height() - e:
            out |= Qt.Edge.BottomEdge
        return out

    def _pull(self, mouse):
        """Resize by hand, where the system does not do it for a window without frame (macOS)."""
        e, start, g = self._resize
        d, m = (mouse - start).toPoint(), self.minimumSizeHint().expandedTo(self.minimumSize())
        r, E = QRect(g), Qt.Edge
        if e & E.LeftEdge:
            r.setLeft(min(g.left() + d.x(), g.right() + 1 - m.width()))
        if e & E.RightEdge:
            r.setRight(max(g.right() + d.x(), g.left() - 1 + m.width()))
        if e & E.TopEdge:
            r.setTop(min(g.top() + d.y(), g.bottom() + 1 - m.height()))
        if e & E.BottomEdge:
            r.setBottom(max(g.bottom() + d.y(), g.top() - 1 + m.height()))
        self.setGeometry(r)

    def mouseReleaseEvent(self, _ev):
        self._resize = None

    def mouseMoveEvent(self, ev):
        if self._resize is not None:
            self._pull(ev.globalPosition())
            return
        E, C = Qt.Edge, Qt.CursorShape
        self.setCursor({E.LeftEdge: C.SizeHorCursor, E.RightEdge: C.SizeHorCursor, E.TopEdge: C.SizeVerCursor,
                        E.BottomEdge: C.SizeVerCursor, E.LeftEdge | E.TopEdge: C.SizeFDiagCursor,
                        E.RightEdge | E.BottomEdge: C.SizeFDiagCursor, E.RightEdge | E.TopEdge: C.SizeBDiagCursor,
                        E.LeftEdge | E.BottomEdge: C.SizeBDiagCursor}.get(self.edges(ev.position()), C.ArrowCursor))

    def mousePressEvent(self, ev):
        h = self.windowHandle()
        if ev.button() != Qt.MouseButton.LeftButton or h is None:
            return
        e = self.edges(ev.position())
        if e:
            if not h.startSystemResize(e):
                self._resize = (e, ev.globalPosition(), self.geometry())
        else:
            h.startSystemMove()

    def mouseDoubleClickEvent(self, ev):
        if ev.position().y() < self.panel.y():              # on the header: large and back
            self.showNormal() if self.isMaximized() else self.showMaximized()

    # opening and closing -----------------------------------------------------------
    def _new_session(self) -> F.Ft950Session:
        """One session per opening: what an earlier one still had to say no longer counts."""
        self._gen += 1
        emit, gen = self._bridge.event.emit, self._gen
        return F.Ft950Session(lambda c: self.cat.yaesu_query(c), lambda c: self.cat.yaesu_send(c),
                              lambda kind, data: emit(kind, (gen, data)))

    def open(self):
        if not self._timer.isActive():
            self.tx_box.setChecked(False)
            self.session = self._new_session()
            self.session.start()
        self._timer.start(700)
        self.showNormal() if self.isMinimized() else self.show()
        self.raise_()
        self.activateWindow()
        self.panel.setFocus()

    def shutdown(self):
        """Stop talking to the radio; a transmission started here ends first."""
        self.panel.let_go()
        self.session.stop("MX0;" if self.control.mox_by_us else "")
        self.control.mox_by_us = self.cat.panel_tx = False
        self._gen += 1                           # late answers no longer count
        self._timer.stop()
        self.control.lost()

    def closeEvent(self, ev):
        g = self.normalGeometry() if self.isMaximized() or self.isMinimized() else self.geometry()
        if isinstance(getattr(self.cfg, "dialog_geometries", None), dict):
            self.cfg.dialog_geometries[GEOM] = [g.x(), g.y(), g.width(), g.height()]
        self.shutdown()
        super().closeEvent(ev)

    def changeEvent(self, ev):
        if ev.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            self.panel.let_go()                  # TXW must not stay on when the mouse-up goes elsewhere
        super().changeEvent(ev)

    # from the session ---------------------------------------------------------------
    def _on_event(self, kind: str, msg):
        gen, data = msg
        if gen != self._gen:
            return
        c = self.control
        if kind == "model":
            self._model = data
        elif kind == "online":
            if data:
                c.st["on"] = True
            else:
                c.lost()
        elif kind == "values":
            c.apply(data)
        elif kind == "done":
            c.apply(data[1], data[0])
        if kind in ("values", "done") and c.st["on"] and c.st["freq"]:
            self.cat.follow(c.st["freq"])
        if kind in ("model", "online"):
            self._show_state()
        self.panel.refresh()

    # keys -----------------------------------------------------------------------------
    def _key(self, what: str, name: str):
        c = self.control
        if what == "press" and c.st["on"] and name in ("MENU", "C.S"):
            self.open_menu(name)
        elif what == "press":
            c.press(name)
        elif what == "hold":
            c.hold(name)
        else:
            c.momentary(name, what == "down")
        self.cat.panel_tx = c.mox_by_us
        self.panel.refresh()

    def open_menu(self, name: str):
        nr = int(getattr(self.cfg, "ft950_cs_menu", 0) or 0)
        if name == "C.S" and not nr:
            self._say(t("ft950.cs_unset"))
        d = MenuDialog(self, nr if name == "C.S" and nr else getattr(self, "_menu_nr", 1))
        d.exec()
        self._menu_nr = d.nr.value()
        d.deleteLater()

    def _allow_tx(self, on: bool):
        self.control.allow_tx = on
        if not on:
            self.control.set_mox(False)
            self.cat.panel_tx = False
        self.panel.refresh()

    # the line below the panel -------------------------------------------------------
    def _notice(self, key: str, **kw):
        self._say(t(f"ft950.say.{key}", **kw))

    def _say(self, text: str):
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {S.AMBER}; background: transparent;")
        self._say_until.start(4500)

    def _show_state(self):
        if self._say_until.isActive():
            return
        cat, col = self.cat, S.AMBER
        if not getattr(cat._cfg, "cat_enabled", False):
            s = t("ft950.state.cat_off")
        elif cat._cat._kind() != "yaesu8":
            s = t("ft950.state.wrong_type")
        elif not cat.yaesu_ready:
            s = t("ft950.state.connecting")
        elif self.control.st["on"]:
            s, col = t("ft950.state.online"), S.GREEN
        elif self._model not in (None, F.MODEL_ID):
            s = t("ft950.state.other", id=self._model)
        else:
            s = t("ft950.state.off")
        self.status.setText(s)
        self.status.setStyleSheet(f"color: {col}; background: transparent;")
