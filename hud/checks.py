"""
HAMIOS 6 — één vinkjesstijl voor de hele HUD.

Vakjes en keuzerondjes worden als kleine PNG's getekend (QSS kan geen vinkje
tekenen) en via ::indicator gebruikt door QCheckBox, QRadioButton en de
vinkjes in lijsten/bomen (QAbstractItemView). Zo zien Lagen, Instellingen,
de sheets (Satellieten beheren) en de ingebedde v5-lijsten er hetzelfde uit.

Uit:  donker vakje met een duidelijk lichte rand (goed zichtbaar op glas)
Aan:  oranje vlak met een donker ✓
"""

from __future__ import annotations

import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen

from modules._appdir import APP_DIR
from modules.ui_images import cached_png

from . import style as S

_DIR = os.path.join(APP_DIR, "config", "ui")
_N = 48                                     # tekenformaat; Qt schaalt naar het vakje


def _img(name: str, fill: str | None, border: str, mark: str = "", round_: bool = False,
         mark_color: str = S.ACCENT_INK) -> str:
    return cached_png(_DIR, f"hud_{name}", (_N, fill, border, mark, round_, mark_color),
                      lambda: _draw(fill, border, mark, round_, mark_color))


def _draw(fill: str | None, border: str, mark: str, round_: bool, mark_color: str) -> QImage:
    img = QImage(_N, _N, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    bw = _N * 0.09
    r = QRectF(bw / 2, bw / 2, _N - bw, _N - bw)
    p.setPen(QPen(QColor(border), bw))
    p.setBrush(QColor(fill) if fill else QColor(255, 255, 255, 18))
    if round_:
        p.drawEllipse(r)
    else:
        p.drawRoundedRect(r, _N * 0.22, _N * 0.22)
    if mark == "v":
        pen = QPen(QColor(mark_color), _N * 0.13, Qt.PenStyle.SolidLine,
                   Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath(QPointF(_N * .24, _N * .52))
        path.lineTo(QPointF(_N * .43, _N * .70))
        path.lineTo(QPointF(_N * .77, _N * .31))
        p.drawPath(path)
    elif mark == "-":
        p.setPen(QPen(QColor(mark_color), _N * 0.13, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(_N * .28, _N * .5), QPointF(_N * .72, _N * .5))
    elif mark == "o":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(mark_color))
        p.drawEllipse(QPointF(_N / 2, _N / 2), _N * 0.17, _N * 0.17)
    p.end()
    return img


def _make() -> dict[str, str]:
    os.makedirs(_DIR, exist_ok=True)
    off_b, hover_b, dis_b = "#9aa7b4", S.ACCENT, "#4a525c"
    return {
        "off":       _img("off", None, off_b),
        "off_hover": _img("off_hover", None, hover_b),
        "on":        _img("on", S.ACCENT, S.ACCENT, "v"),
        "part":      _img("part", S.ACCENT, S.ACCENT, "-"),
        "off_dis":   _img("off_dis", None, dis_b),
        "on_dis":    _img("on_dis", "#5a4a35", "#5a4a35", "v", mark_color="#2a2015"),
        "r_off":     _img("r_off", None, off_b, round_=True),
        "r_hover":   _img("r_hover", None, hover_b, round_=True),
        "r_on":      _img("r_on", None, S.ACCENT, "o", round_=True, mark_color=S.ACCENT),
        "r_dis":     _img("r_dis", None, dis_b, round_=True),
    }


try:
    IMG = _make()
except Exception:                           # alleen-lezen map o.i.d.: dan Qt-standaard
    IMG = {}


def _qss() -> str:
    if not IMG:
        return ""
    i = IMG
    box = "QCheckBox::indicator, QAbstractItemView::indicator, QGroupBox::indicator"
    def sel(state):
        return ", ".join(f"{s.strip()}{state}" for s in box.split(","))
    return (
        f"{box} {{ width: 16px; height: 16px; border: none; background: transparent;"
        f" image: url(\"{i['off']}\"); }}"
        + f"{sel(':hover')} {{ image: url(\"{i['off_hover']}\"); }}"
        + f"{sel(':checked')} {{ image: url(\"{i['on']}\"); }}"
        + f"{sel(':indeterminate')} {{ image: url(\"{i['part']}\"); }}"
        + f"{sel(':disabled')} {{ image: url(\"{i['off_dis']}\"); }}"
        + f"{sel(':checked:disabled')} {{ image: url(\"{i['on_dis']}\"); }}"
        + f"QRadioButton::indicator {{ width: 15px; height: 15px; border: none; background: transparent;"
          f" image: url(\"{i['r_off']}\"); }}"
          f"QRadioButton::indicator:hover {{ image: url(\"{i['r_hover']}\"); }}"
          f"QRadioButton::indicator:checked {{ image: url(\"{i['r_on']}\"); }}"
          f"QRadioButton::indicator:disabled {{ image: url(\"{i['r_dis']}\"); }}"
    )


# Tooltips (muis-over): Qt geeft een tooltip de stylesheet van het onderdeel mee; de
# HUD-regels ('QWidget { background: transparent }', donkere tekst) maakten ze dan leeg
# (zwarte tekst op zwart, of doorzichtig). Deze regel staat in de app-stijl en in elke
# stylesheet die CHECK_QSS gebruikt, zodat hij overal wint.
TOOLTIP_QSS = ("QToolTip { color: #e6edf3; background-color: #111a24; border: 1px solid rgba(255,255,255,0.22);"
               " border-radius: 6px; padding: 5px 8px; font-size: 12px; }")

# The opened list of a dropdown: dark everywhere. Without this rule macOS and Windows show their
# own white menu (6.12.0: every list of the Antenna Designer). combobox-popup 0: a plain list, not
# the Mac menu, which keeps white edges and white scroll arrows around a dark list. In the app style and in each
# stylesheet that uses CHECK_QSS; a window's own rule for its lists still wins.
POPUP_QSS = ("QComboBox { combobox-popup: 0; }"
             "QComboBox QAbstractItemView { background: #0d141b; color: #e6edf3; border: 1px solid rgba(255,255,255,0.15);"
             " outline: none; selection-background-color: rgba(255,154,31,0.25); selection-color: #e6edf3; }"
             "QComboBox QAbstractItemView::item { min-height: 22px; padding: 0 8px; color: #e6edf3; }"
             "QComboBox QAbstractItemView::item:selected { background: rgba(255,154,31,0.25); }"
             "QComboBox QAbstractItemView QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }"
             "QComboBox QAbstractItemView QScrollBar::handle:vertical { background: rgba(255,255,255,0.22);"
             " border-radius: 4px; min-height: 24px; }"
             "QComboBox QAbstractItemView QScrollBar::add-line:vertical,"
             " QComboBox QAbstractItemView QScrollBar::sub-line:vertical { height: 0; }"
             "QComboBoxPrivateContainer { background: #0d141b; border: none; }")

CHECK_QSS = _qss() + TOOLTIP_QSS + POPUP_QSS
