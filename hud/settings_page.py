"""
HAMIOS 6 — Instellingen in HUD-stijl.

Een glazen blad over het scherm: links de tabbladen en een zoekveld, rechts
kaarten per onderwerp in twee kolommen. Alles wordt opgebouwd uit
hud/settings_schema.py; elk veld werkt direct (de kern past het toe en
bewaart het). De logica komt uit v5 (poorten zoeken, CAT-test, presets,
CAT-terminal, bronnen, thema-designer, profielen) — alleen de vorm is nieuw.
"""

from __future__ import annotations

import os
import threading
from dataclasses import asdict

from PySide6.QtCore import Qt, QTimer, Signal, QSize
from PySide6.QtGui import QColor, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
                               QPushButton, QSpinBox, QDoubleSpinBox, QComboBox, QCheckBox,
                               QRadioButton, QButtonGroup, QScrollArea, QFrame, QToolButton,
                               QMessageBox, QSizePolicy, QSlider)

from modules.config import AppConfig, save_config
from modules.i18n import tr

from . import map_styles as MS
from . import settings_schema as SS
from . import style as S
from .glass import GlassPanel, IconButton, caps_label, icon, label
from .strings import t


def L(key: str) -> str:
    """Label: '6:sleutel' = HAMIOS 6-tekst, 'a.b' = v5-sleutel, anders letterlijk."""
    if not isinstance(key, str):
        return str(key)
    if key.startswith("6:"):
        return t(key[2:])
    if key and " " not in key and not key[0].isdigit():
        return tr(key)                  # v5-sleutel; onbekend → de tekst zelf
    return key


def _clean(text: str) -> str:
    """v5-labels eindigen vaak op ':' en beginnen soms met een emoji."""
    text = text.strip().rstrip(":").strip()
    parts = text.split("  ", 1)
    if len(parts) == 2 and len(parts[0]) <= 2:
        text = parts[1].strip()
    return text


QSS = f"""
QWidget {{ color: {S.TEXT}; font-size: 13px; font-family: "{S.ui_font().family()}"; }}
QLabel {{ background: transparent; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.12);
    border-radius: 8px; padding: 4px 8px; min-height: 22px; color: {S.TEXT};
    selection-background-color: rgba(255,154,31,0.35); }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {S.ACCENT}; }}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{
    color: rgba(255,255,255,0.3); border-color: rgba(255,255,255,0.05); }}
QComboBox QAbstractItemView {{ background: #0d141b; color: {S.TEXT}; border: 1px solid rgba(255,255,255,0.15);
    selection-background-color: rgba(255,154,31,0.25); }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 16px; }}
QCheckBox, QRadioButton {{ spacing: 10px; background: transparent; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: rgba(255,255,255,0.3); }}
QPushButton {{ background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.14);
    border-radius: 8px; padding: 6px 14px; color: {S.TEXT}; }}
QPushButton:hover {{ border-color: {S.ACCENT}; }}
QPushButton#primary {{ background: {S.ACCENT}; color: {S.ACCENT_INK}; border: none; font-weight: 600; }}
QPushButton#danger {{ color: {S.RED}; }}
QPushButton:disabled {{ color: rgba(255,255,255,0.28); border-color: rgba(255,255,255,0.06); background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ width: 8px; background: transparent; }}
QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.18); border-radius: 4px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
"""
from .checks import CHECK_QSS as _HUD_CHECKS
QSS += _HUD_CHECKS


# ══════════════════════════════════════════════════════════════════════════════
class _Card(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setStyleSheet("QFrame#card { background: rgba(255,255,255,0.03);"
                           " border: 1px solid rgba(255,255,255,0.07); border-radius: 14px; }")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(16, 14, 16, 14)
        self.v.setSpacing(8)
        self.v.addWidget(caps_label(_clean(title)))


class SettingsScreen(GlassPanel):
    closed = Signal()
    resized = Signal()                 # andere inhoud → venster past de hoogte aan

    def __init__(self, core, window, parent=None):
        super().__init__(parent)                        # HUD-glas, zoals de andere panelen
        self._core, self._window = core, window
        self.tabs = SS.build()
        self.current = "station"
        self.editors: dict[str, tuple] = {}            # attr → (widget, setter)
        self._apply_timer = QTimer(self)
        self._apply_timer.setSingleShot(True)
        self._apply_timer.setInterval(250)
        self._apply_timer.timeout.connect(self._apply_now)
        self._cat_mon = None
        self.setStyleSheet(QSS)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.setSpacing(0)
        outer.addLayout(row)

        # ── zijbalk ──────────────────────────────────────────────────────────
        nav = QWidget()
        self._nav = nav
        nav.setFixedWidth(250)
        nav.setObjectName("nav")
        nav.setStyleSheet("QWidget#nav { background: transparent; border-right: 1px solid rgba(255,255,255,0.07); }")
        nv = QVBoxLayout(nav)
        nv.setContentsMargins(14, 18, 12, 14)
        nv.setSpacing(4)
        title = QHBoxLayout()
        title.addWidget(label(t("top.settings"), S.display_font(20), S.TEXT))
        title.addStretch(1)
        nv.addLayout(title)
        nv.addSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("set6.find"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._on_search)
        nv.addWidget(self.search)
        nv.addSpacing(8)
        self.nav_buttons: dict[str, QPushButton] = {}
        group = QButtonGroup(self)
        self.nav_group = group
        for tab in self.tabs:
            b = QPushButton(_clean(L(tab.title)))
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(40)
            b.setStyleSheet(
                f"QPushButton {{ text-align: left; padding: 0 12px; border: none; border-radius: 10px;"
                f" background: transparent; color: {S.TEXT_2}; font-size: 14px; }}"
                f"QPushButton:checked {{ background: rgba(255,154,31,0.14); color: {S.ACCENT}; font-weight: 600; }}"
                f"QPushButton:hover:!checked {{ background: rgba(255,255,255,0.05); }}")
            b.clicked.connect(lambda _=False, k=tab.key: self.show_tab(k))
            group.addButton(b)
            nv.addWidget(b)
            self.nav_buttons[tab.key] = b
        nv.addStretch(1)
        row.addWidget(nav)

        # ── inhoud ───────────────────────────────────────────────────────────
        right = QVBoxLayout()
        right.setContentsMargins(26, 16, 18, 14)
        right.setSpacing(10)
        head = QHBoxLayout()
        self.h_title = label("", S.display_font(22), S.TEXT)
        head.addWidget(self.h_title)
        head.addStretch(1)
        self.status = label("", S.ui_font(12), S.GREEN)
        head.addWidget(self.status)
        head.addSpacing(8)
        self.close_btn = QPushButton(t("set6.close"))
        self.close_btn.setToolTip(t("set6.close_tip"))
        self.close_btn.clicked.connect(lambda: self.close_sheet(save=False))
        head.addWidget(self.close_btn)
        self.save_btn = QPushButton(t("set6.save_close"))
        self.save_btn.setObjectName("primary")
        self.save_btn.clicked.connect(lambda: self.close_sheet(save=True))
        head.addWidget(self.save_btn)
        right.addLayout(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }"
                                  " QScrollArea > QWidget > QWidget { background: transparent; }")
        right.addWidget(self.scroll, 1)
        foot = QHBoxLayout()
        self.reset_btn = QPushButton(t("set6.default_tab"))
        self.reset_btn.setObjectName("danger")
        self.reset_btn.clicked.connect(self._reset_tab)
        foot.addWidget(self.reset_btn)
        foot.addStretch(1)
        right.addLayout(foot)
        row.addLayout(right, 1)
        self.hide()

    # ── openen / sluiten ──────────────────────────────────────────────────────
    def open_sheet(self, tab: str | None = None):
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._open_cfg = asdict(self._core.cfg)     # voor Sluiten zonder opslaan
        self._ant_fill(self._core.cfg.cat_band_antenna)            # antenna per band as stored now
        self.show_tab(tab or self.current)
        self.show()
        self.raise_()
        self.setFocus()

    def close_sheet(self, save: bool = False):
        """Opslaan en sluiten, of sluiten en alles terugzetten zoals het bij openen was."""
        if self.isHidden():
            return
        if self._apply_timer.isActive():
            self._apply_timer.stop()
            self._apply_now()
        cfg = self._core.cfg
        snap = getattr(self, "_open_cfg", None)
        if not save and snap is not None:
            changed = False
            mine = SS.covered_attrs() | {"theme", "custom_theme", "map_style", "map_follow_theme",
                                         "source_intervals", "refresh_interval", "cat_band_antenna"}
            for k, v in snap.items():
                if k in mine and getattr(cfg, k, None) != v:      # alleen wat dit scherm instelt
                    setattr(cfg, k, v)
                    changed = True
            if changed:
                self._core.apply_settings(cfg)
        save_config(cfg)            # bij Sluiten: de oude waarden (ook na een tussentijds opgeslagen profiel)
        self._open_cfg = None
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.close_sheet(save=False)
            return
        super().keyPressEvent(ev)

    def preferred_height(self, width: int) -> int:
        """Zo hoog als het huidige tabblad nodig heeft (navigatie minstens helemaal zichtbaar)."""
        page = self.scroll.widget()
        ph = 0
        if page is not None:
            inner = max(300, width - 250 - 26 - 18 - 12)
            lay = page.layout()
            ph = lay.totalHeightForWidth(inner) if lay.hasHeightForWidth() else page.sizeHint().height()
        content = 16 + 44 + 10 + ph + 10 + 40 + 14
        return max(self._nav.sizeHint().height(), content) + 6

    # ── tabbladen ─────────────────────────────────────────────────────────────
    def show_tab(self, key: str):
        tab = next((tb for tb in self.tabs if tb.key == key), self.tabs[0])
        self.current = tab.key
        for k, b in self.nav_buttons.items():
            b.setChecked(k == tab.key)
        self.h_title.setText(_clean(L(tab.title)))
        self.reset_btn.setVisible(any(sec.fields for sec in tab.sections))
        self._render(tab.sections)

    def _on_search(self, text: str):
        q = text.strip().lower()
        if not q:
            self.show_tab(self.current)
            return
        hits = []
        for tab in self.tabs:
            for sec in tab.sections:
                fields = [f for f in sec.fields
                          if q in _clean(L(f.label)).lower() or q in f.attr.lower()
                          or q in _clean(L(sec.title)).lower()]
                if fields:
                    hits.append(SS.Section(f"{_clean(L(tab.title))} · {_clean(L(sec.title))}", fields))
        self.nav_group.setExclusive(False)
        for b in self.nav_buttons.values():
            b.setChecked(False)
        self.nav_group.setExclusive(True)
        n = sum(len(s.fields) for s in hits)
        self.h_title.setText(t("set6.found", n=n) if n else t("set6.none_found"))
        self.reset_btn.hide()
        self._render(hits)

    # ── opbouwen ──────────────────────────────────────────────────────────────
    def _render(self, sections: list):
        self.editors.clear()
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 8, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(16)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        r = c = 0
        for sec in sections:
            card = _Card(L(sec.title))
            for f in sec.fields:
                self._add_field(card.v, f)
            if sec.extra:
                getattr(self, f"_extra_{sec.extra}")(card.v)
            if sec.note:
                n = label(L(sec.note), S.ui_font(12), S.MUTED)
                n.setWordWrap(True)
                card.v.addWidget(n)
            card.v.addStretch(1)
            if sec.wide:
                if c:
                    r, c = r + 1, 0
                grid.addWidget(card, r, 0, 1, 2)
                r += 1
            else:
                grid.addWidget(card, r, c)
                c = 1 - c
                if c == 0:
                    r += 1
        grid.setRowStretch(r + 1, 1)
        page.setAutoFillBackground(False)
        page.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.scroll.setWidget(page)
        self._sync_enabled()
        QTimer.singleShot(0, self, self.resized.emit)

    def _add_field(self, lay: QVBoxLayout, f: SS.Field):
        cfg = self._core.cfg
        val = getattr(cfg, f.attr)
        tip = L(f.tip) if f.tip else ""
        if f.kind == "check":
            w = QCheckBox(_clean(L(f.label)))
            w.setChecked(bool(val))
            w.toggled.connect(lambda v, ff=f: self._set(ff, bool(v)))
            setter = lambda v, ww=w: ww.setChecked(bool(v))
            w.setToolTip(tip)
            lay.addWidget(w)
            self.editors[f.attr] = (w, setter)
            return
        if f.kind == "lang":
            box = QHBoxLayout()
            grp = QButtonGroup(self)
            from modules.i18n import LANGUAGES, LANGUAGE_NAMES
            for code, name in ((c, LANGUAGE_NAMES[c]) for c in LANGUAGES):
                rb = QRadioButton(name)
                rb.setProperty("lang_code", code)
                rb.setChecked(val == code)
                rb.toggled.connect(lambda on, cc=code, ff=f: on and self._set(ff, cc))
                grp.addButton(rb)
                box.addWidget(rb)
            box.addStretch(1)
            lay.addLayout(box)
            self.editors[f.attr] = (grp, lambda v, g=grp: [b.setChecked(b.property("lang_code") == v)
                                                          for b in g.buttons()])
            return
        if f.kind in ("int", "float"):
            w = QDoubleSpinBox() if f.kind == "float" else QSpinBox()
            if f.kind == "float":
                w.setDecimals(f.decimals)
            w.setRange(f.lo, f.hi)
            w.setSingleStep(f.step)
            w.setSuffix(f.suffix)
            if f.hex:
                w.setDisplayIntegerBase(16)
                w.setPrefix("0x")
            w.setValue(val)
            w.setMinimumWidth(110)
            w.valueChanged.connect(lambda v, ff=f: self._set(ff, v))
            setter = lambda v, ww=w: ww.setValue(v)
        elif f.kind == "slider":
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(8)
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(int(f.lo), int(f.hi))
            sl.setCursor(Qt.CursorShape.PointingHandCursor)
            w.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            sl.setStyleSheet(                            # HUD-kleuren i.p.v. het blauw van Windows
                "QSlider { background: transparent; }"
                "QSlider::groove:horizontal { height: 4px; border-radius: 2px;"
                " background: rgba(255,255,255,0.14); }"
                f"QSlider::sub-page:horizontal {{ height: 4px; border-radius: 2px; background: {S.ACCENT}; }}"
                f"QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0;"
                f" border-radius: 7px; background: {S.ACCENT}; border: 2px solid #0d141b; }}")
            shown = label("", S.ui_font(12), S.TEXT_2)
            shown.setFixedWidth(52)
            shown.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            h.addWidget(sl, 1)
            h.addWidget(shown)

            def _show(v, sl=sl, shown=shown, ff=f):
                if v is None or int(v) < 0:              # nog niet ingesteld: waarde van nu tonen
                    v = self._window.panel_transparency() if hasattr(self._window, "panel_transparency") else 0
                sl.blockSignals(True)
                sl.setValue(int(v))
                sl.blockSignals(False)
                shown.setText(f"{int(v)}{ff.suffix}")
            _show(val)
            sl.valueChanged.connect(lambda v, ff=f, sh=shown: (sh.setText(f"{v}{ff.suffix}"), self._set(ff, int(v))))
            setter = _show
        elif f.kind == "choice":
            w = QComboBox()
            for data, lbl in f.options:
                w.addItem(L(lbl), data)
            idx = w.findData(val)
            if idx < 0:
                w.addItem(str(val), val)
                idx = w.count() - 1
            w.setCurrentIndex(idx)
            w.currentIndexChanged.connect(lambda _i, ww=w, ff=f: self._set(ff, ww.currentData()))
            setter = lambda v, ww=w: ww.setCurrentIndex(max(0, ww.findData(v)))
        elif f.kind == "port":
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            cb = QComboBox()
            cb.setEditable(True)
            cb.lineEdit().setPlaceholderText(f.placeholder)
            scan = QPushButton("↻")
            scan.setToolTip(t("set6.scan"))
            scan.setFixedWidth(40)
            h.addWidget(cb, 1)
            h.addWidget(scan)
            self._fill_ports(cb, val)
            scan.clicked.connect(lambda: self._fill_ports(cb, self._core.cfg.cat_port))
            cb.currentTextChanged.connect(lambda _txt, ff=f: self._set(ff, self._port_of(cb)))
            setter = lambda v, c=cb: c.setEditText(str(v))
        else:                                   # text, upper, locator
            w = QLineEdit(str(val or ""))
            w.setPlaceholderText(f.placeholder)
            if f.kind == "upper":
                w.textEdited.connect(lambda txt, ff=f: self._set(ff, txt.strip().upper()))
            elif f.kind == "locator":
                w.editingFinished.connect(lambda ww=w, ff=f: self._locator(ww.text()))
            else:
                w.textEdited.connect(lambda txt, ff=f: self._set(ff, txt.strip()))
            setter = lambda v, ww=w: ww.setText(str(v or ""))
        w.setToolTip(tip)
        row = QHBoxLayout()
        lbl = label(_clean(L(f.label)), S.ui_font(13), S.TEXT_2)
        lbl.setMinimumWidth(170)
        lbl.setWordWrap(True)
        row.setSpacing(12)
        row.addWidget(lbl, 1)
        w.setFixedWidth(S.FIELD_MAX_W)               # compact en gelijk: veld direct naast het label
        row.addWidget(w, 0)
        lay.addLayout(row)
        self.editors[f.attr] = (w, setter)

    # ── waarden ───────────────────────────────────────────────────────────────
    def _set(self, f: SS.Field, value):
        cfg = self._core.cfg
        if getattr(cfg, f.attr) == value:
            return
        setattr(cfg, f.attr, value)
        for extra in f.also_set:
            setattr(cfg, extra, value)
        if f.attr in ("qth_lat", "qth_lon"):
            from modules.settings_dialog import latlon_to_locator
            cfg.qth_locator = latlon_to_locator(cfg.qth_lat, cfg.qth_lon)
            self._refresh_editor("qth_locator")
        if f.attr == "map_follow_theme":
            self._core.set_map_style(cfg.map_style, follow_theme=bool(value))
        if f.attr == "theme" and getattr(cfg, "map_follow_theme", False):
            self._core.set_map_style(cfg.map_style)
        if f.attr == "panel_transparency" and hasattr(self._window, "apply_glass"):
            self._window.apply_glass()                  # meteen zien tijdens het schuiven
        self._sync_enabled()
        self._apply_timer.start()

    def _apply_now(self):
        """Direct tonen (voorbeeld); opslaan gebeurt pas bij Opslaan en sluiten."""
        self._core.apply_settings(self._core.cfg)

    def _refresh_editor(self, attr: str):
        ed = self.editors.get(attr)
        if ed:
            w, setter = ed
            w.blockSignals(True)
            setter(getattr(self._core.cfg, attr))
            w.blockSignals(False)

    def _sync_enabled(self):
        cfg = self._core.cfg
        for f in SS.all_fields(self.tabs):
            if not f.enabled_if or f.attr not in self.editors:
                continue
            v = getattr(cfg, f.enabled_if, False)
            on = (f.enabled_if_text in str(v)) if f.enabled_if_text else bool(v)
            self.editors[f.attr][0].setEnabled(on)
        self._sync_hamlib()

    def _locator(self, text: str):
        from modules.settings_dialog import locator_to_latlon
        cfg = self._core.cfg
        res = locator_to_latlon(text)
        cfg.qth_locator = text.strip().upper()
        if res:
            cfg.qth_lat, cfg.qth_lon = res
            for a in ("qth_lat", "qth_lon"):
                self._refresh_editor(a)
        self._apply_timer.start()

    def _reset_tab(self):
        if QMessageBox.question(self, t("set6.default_tab"), t("set6.reset_q")) != QMessageBox.StandardButton.Yes:
            return
        tab = next(tb for tb in self.tabs if tb.key == self.current)
        d = AppConfig()
        for sec in tab.sections:
            for f in sec.fields:
                setattr(self._core.cfg, f.attr, getattr(d, f.attr))
                for extra in f.also_set:
                    setattr(self._core.cfg, extra, getattr(d, extra))
        self.show_tab(self.current)
        if hasattr(self._window, "apply_glass"):
            self._window.apply_glass()                  # b.v. doorzichtigheid terug naar de kaartstijl
        self._apply_timer.start()

    # ── seriële poorten ───────────────────────────────────────────────────────
    @staticmethod
    def _fill_ports(cb: QComboBox, current: str):
        from modules.settings_dialog import _list_serial_ports
        cb.blockSignals(True)
        cb.clear()
        for port, desc in _list_serial_ports():
            cb.addItem(f"{port}  —  {desc}" if desc else port, port)
        i = cb.findData(current)
        if i >= 0:
            cb.setCurrentIndex(i)
        else:
            cb.setEditText(current or "")
        cb.blockSignals(False)

    @staticmethod
    def _port_of(cb: QComboBox) -> str:
        i = cb.currentIndex()
        if i >= 0 and cb.itemText(i) == cb.currentText():
            return str(cb.itemData(i) or cb.currentText()).strip()
        return cb.currentText().split("—")[0].strip()

    # ══ eigen onderdelen per sectie ════════════════════════════════════════════
    def _buttons(self, lay, *buttons) -> QHBoxLayout:
        row = QHBoxLayout()
        for b in buttons:
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        return row

    def _extra_feedback(self, lay):
        from .feedback import FeedbackForm
        self.feedback = FeedbackForm(self._core.cfg, lambda: getattr(self._window, "current", "") or "")
        lay.addWidget(self.feedback)

    def _extra_map_styles(self, lay):
        grid = QGridLayout()
        grid.setSpacing(10)
        self._style_btns = {}
        for i, st in enumerate(MS.STYLES):
            b = QToolButton()
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setText(t(f"map.{st}") + ("" if MS.is_available(st) else "  ⬇"))
            pm = QPixmap.fromImage(MS.preview(st))
            if not pm.isNull():
                b.setIcon(QIcon(pm.scaled(176, 88, Qt.AspectRatioMode.IgnoreAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation)))
                b.setIconSize(QSize(176, 88))
            b.setMinimumSize(190, 120)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QToolButton {{ background: rgba(255,255,255,0.03); color: {S.TEXT};"
                            f" border: 1px solid rgba(255,255,255,0.12); border-radius: 12px; padding: 6px; }}"
                            f"QToolButton:checked {{ border: 2px solid {S.ACCENT}; background: rgba(255,154,31,0.08); }}"
                            f"QToolButton:disabled {{ color: rgba(255,255,255,0.3); }}")
            b.setChecked(st == getattr(self._core.cfg, "map_style", "classic"))
            b.clicked.connect(lambda _=False, s=st: self._pick_style(s))
            grid.addWidget(b, i // 4, i % 4)
            self._style_btns[st] = b
        lay.addLayout(grid)
        note = label(t("set6.style_note"), S.ui_font(12), S.MUTED)
        note.setWordWrap(True)
        lay.addWidget(note)
        self._sync_styles()

    def _pick_style(self, st: str):
        self._core.set_map_style(st)
        self._sync_styles()

    def _sync_styles(self):
        cfg = self._core.cfg
        follow = bool(getattr(cfg, "map_follow_theme", False))
        for st, b in getattr(self, "_style_btns", {}).items():
            b.setChecked(st == cfg.map_style)
            b.setEnabled(not follow)

    def _extra_lightning_status(self, lay):
        on = bool(getattr(self._core.cfg, "show_lightning", False))
        lay.addWidget(label("● " + (t("set6.lightn_on") if on else t("set6.lightn_off")),
                            S.ui_font(12), S.GREEN if on else S.MUTED))

    def _preview(self, pitch_attr, dur_attr):
        from modules.sound import play_beep
        c = self._core.cfg
        threading.Thread(target=play_beep, args=(int(getattr(c, pitch_attr)), int(getattr(c, dur_attr))),
                         daemon=True).start()

    def _extra_preview_alert(self, lay):
        b = QPushButton("▶  " + t("set6.preview"))
        b.clicked.connect(lambda: self._preview("lightning_alert_pitch", "lightning_alert_duration"))
        self._buttons(lay, b)

    def _extra_preview_warn(self, lay):
        b = QPushButton("▶  " + t("set6.preview"))
        b.clicked.connect(lambda: self._preview("lightning_beep_pitch", "lightning_beep_duration"))
        self._buttons(lay, b)

    def _extra_cat_actions(self, lay):
        term = QPushButton(t("set6.terminal"))
        term.clicked.connect(self._open_terminal)
        test = QPushButton(t("set6.test"))
        test.setObjectName("primary")
        self.cat_status = label("", S.ui_font(12), S.MUTED)
        self.cat_status.setWordWrap(True)
        test.clicked.connect(self._test_cat)
        self._buttons(lay, test, term)
        lay.addWidget(self.cat_status)

    def _open_terminal(self):
        from modules.cat_monitor import CatMonitorWindow
        if self._cat_mon is not None:
            return                                   # staat al open als sheet
        from .sheet import open_sheet
        self._cat_mon = CatMonitorWindow(self._core.cat._cat if self._core.cat else None)
        sh = open_sheet(self, self._cat_mon, t("con.cat_log"), size=(760, 600))
        sh.closed.connect(lambda: setattr(self, "_cat_mon", None))

    def _test_cat(self):
        """Zelfde test als v5: poort openen en de radio om zijn ID vragen."""
        from copy import copy
        from modules.cat_interface import CatInterface, get_instance
        from modules.settings_dialog import _RADIO_ID_MAP, _friendly_serial_error
        existing = get_instance()
        if existing and existing.connected:
            existing.disconnect()
        cat = CatInterface(copy(self._core.cfg))
        ok, err = cat.connect()
        if not ok:
            self.cat_status.setText("✘  " + _friendly_serial_error(err))
            self.cat_status.setStyleSheet(f"color: {S.RED}; background: transparent;")
        else:
            id_ok, resp = cat.identify()
            cat.disconnect()
            if id_ok:
                self.cat_status.setText(tr("cat.status.ok", rig=_RADIO_ID_MAP.get(resp, resp)))
                self.cat_status.setStyleSheet(f"color: {S.GREEN}; background: transparent;")
            else:
                self.cat_status.setText(tr("cat.status.open"))
                self.cat_status.setStyleSheet(f"color: {S.AMBER}; background: transparent;")
        if self._core.cat is not None:
            self._core.cat.apply_config(self._core.cfg)      # weer verbinden zoals ingesteld

    def _extra_cat_presets(self, lay):
        self._hamlib_box(lay)
        lay.addWidget(label(t("set6.presets"), S.ui_font(12), S.MUTED))
        row = []
        for name, rtype, baud, bits, par, stop in [
            ("FT-950", "Yaesu (FT-950/2000/DX/3000/5000)", 38400, 8, "Geen", "2"),
            ("FT-817", "Yaesu (FT-817/857/897)", 9600, 8, "Geen", "2"),
            ("TS-590", "Kenwood / Elecraft", 9600, 8, "Geen", "1"),
            ("K3/KX3", "Kenwood / Elecraft", 38400, 8, "Geen", "1"),
        ]:
            b = QPushButton(name)
            b.setToolTip(f"{rtype} · {baud} baud {bits}N{stop}")
            b.clicked.connect(lambda _=False, v=(rtype, baud, bits, par, stop): self._preset(*v))
            row.append(b)
        self._buttons(lay, *row)

    # ── antenna port per band: only a warning when tuning (modules.antenna_map) ─
    def _extra_cat_antennas(self, lay):
        from PySide6.QtWidgets import QComboBox, QGridLayout
        from modules.antenna_map import BANDS, PORTS
        from modules.band_colors import band_color
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(6)
        cols = 4
        self.ant_cbs = {}
        cur = dict(getattr(self._core.cfg, "cat_band_antenna", None) or {})
        for i, band in enumerate(BANDS):
            lb = label(band, S.ui_font(12, QFont.Weight.DemiBold), band_color(band))
            cb = QComboBox()
            cb.addItem("—", 0)
            for p in PORTS:
                cb.addItem(f"ANT {p}", p)
            cb.setCurrentIndex(max(0, cb.findData(int(cur.get(band, 0) or 0))))
            cb.setMinimumWidth(92)
            cb.currentIndexChanged.connect(lambda _i, b=band, c=cb: self._ant_changed(b, c.currentData()))
            self.ant_cbs[band] = cb
            r, c = divmod(i, cols)
            g.addWidget(lb, r, c * 2)
            g.addWidget(cb, r, c * 2 + 1)
        for c in range(cols):
            g.setColumnStretch(c * 2 + 1, 1)
        box = QWidget()
        box.setLayout(g)
        lay.addWidget(box)
        self.editors["cat_band_antenna"] = (box, self._ant_fill)    # saved CAT setups restore it too

    def _ant_fill(self, value):
        cur = dict(value or {})
        for band, cb in getattr(self, "ant_cbs", {}).items():
            cb.blockSignals(True)
            cb.setCurrentIndex(max(0, cb.findData(int(cur.get(band, 0) or 0))))
            cb.blockSignals(False)

    def _ant_changed(self, band: str, port):
        cfg = self._core.cfg
        m = dict(getattr(cfg, "cat_band_antenna", None) or {})
        if port:
            m[band] = int(port)
        else:
            m.pop(band, None)
        cfg.cat_band_antenna = m
        save_config(cfg)

    # ── bewaarde CAT-instellingen: terugvallen op een combinatie die werkte ─────
    def _extra_cat_saved(self, lay):
        new = QHBoxLayout()
        self.cs_name = QLineEdit()
        self.cs_name.setPlaceholderText(t("catsave.name_ph"))
        self.cs_name.returnPressed.connect(self._cs_save)
        save = QPushButton(t("catsave.save"))
        save.setObjectName("primary")
        save.clicked.connect(self._cs_save)
        new.addWidget(self.cs_name, 1)
        new.addWidget(save)
        lay.addLayout(new)
        self.cs_list = QVBoxLayout()
        self.cs_list.setSpacing(6)
        lay.addLayout(self.cs_list)
        self.cs_msg = label("", S.ui_font(12), S.MUTED)
        self.cs_msg.setWordWrap(True)
        lay.addWidget(self.cs_msg)
        self._cs_fill()

    def _cs_fill(self):
        from modules import cat_setups as CS
        while self.cs_list.count():
            it = self.cs_list.takeAt(0)
            if it.layout() is not None:
                while it.layout().count():
                    sub = it.layout().takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()
            if it.widget():
                it.widget().deleteLater()
        items = CS.load()
        if not items:
            self.cs_list.addWidget(label(t("catsave.none"), S.ui_font(12), S.MUTED))
        for d in items:
            row = QHBoxLayout()
            name = label(d["name"], S.ui_font(14), S.TEXT)
            name.setToolTip(CS.describe(d["values"]))
            row.addWidget(name, 1)
            for txt, fn, obj in ((t("catsave.use"), self._cs_use, "primary"),
                                 (t("set6.prof_over"), self._cs_over, ""),
                                 (t("set6.prof_del"), self._cs_del, "danger")):
                b = QPushButton(txt)
                if obj:
                    b.setObjectName(obj)
                b.setToolTip(CS.describe(d["values"]))
                b.clicked.connect(lambda _=False, n=d["name"], f=fn: f(n))
                row.addWidget(b)
            self.cs_list.addLayout(row)

    def _cs_say(self, text: str, ok: bool = True):
        self.cs_msg.setText(text)
        self.cs_msg.setStyleSheet(f"color: {S.GREEN if ok else S.RED}; background: transparent;")

    def _cs_save(self):
        from modules import cat_setups as CS
        name = self.cs_name.text().strip()
        if not name:
            self._cs_say(t("catsave.need_name"), False)
            return
        CS.save(name, self._core.cfg)
        self.cs_name.clear()
        self._cs_fill()
        self._cs_say(t("catsave.saved", name=name))

    def _cs_over(self, name: str):
        from modules import cat_setups as CS
        CS.save(name, self._core.cfg)
        self._cs_fill()
        self._cs_say(t("catsave.saved", name=name))

    def _cs_del(self, name: str):
        from modules import cat_setups as CS
        if QMessageBox.question(self, t("set6.prof_del"), t("catsave.delete_q", name=name)) \
                != QMessageBox.StandardButton.Yes:
            return
        CS.remove(name)
        self._cs_fill()
        self._cs_say("")

    def _cs_use(self, name: str):
        """Bewaarde instellingen terugzetten; CAT verbindt daarna opnieuw zoals ingesteld."""
        from modules import cat_setups as CS
        if not CS.apply(self._core.cfg, name):
            return
        for k in CS.KEYS:
            self._refresh_editor(k)
        self._hl_models = None                       # Hamlib-keuze opnieuw tonen
        self._sync_enabled()
        self._apply_timer.start()
        self._cs_say(t("catsave.used", name=name))

    # ── Hamlib: merk en type kiezen (radiotype "Hamlib (300+ radios)") ─────────
    def _hamlib_box(self, lay):
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 6)
        v.setSpacing(8)
        self.hl_box = box
        self.hl_brand, self.hl_model = QComboBox(), QComboBox()
        for text, w in ((t("hl.brand"), self.hl_brand), (t("hl.model"), self.hl_model)):
            w.setMaxVisibleItems(20)
            h = QHBoxLayout()
            h.setSpacing(12)
            lb = label(text, S.ui_font(13), S.TEXT_2)
            lb.setMinimumWidth(170)
            h.addWidget(lb, 1)
            w.setFixedWidth(S.FIELD_MAX_W)
            h.addWidget(w, 0)
            v.addLayout(h)
        self.hl_info = label("", S.ui_font(12), S.MUTED)
        self.hl_info.setWordWrap(True)
        v.addWidget(self.hl_info)
        lay.addWidget(box)
        self._hl_models = None
        self.hl_brand.currentTextChanged.connect(self._hl_fill_models)
        self.hl_model.currentIndexChanged.connect(self._hl_pick)
        self._sync_hamlib()

    def _sync_hamlib(self):
        from shiboken6 import isValid
        if not hasattr(self, "hl_box") or not isValid(self.hl_box):    # andere tab: al opgeruimd
            return
        on = str(getattr(self._core.cfg, "cat_radio_type", "")).startswith("Hamlib (")
        self.hl_box.setVisible(on)
        if on and self._hl_models is None:
            self._hl_load()

    def _hl_load(self):
        from modules import hamlib as H
        cfg = self._core.cfg
        exe = H.find_rigctld(getattr(cfg, "cat_rigctld_path", "") or "")
        self._hl_models = H.list_models(exe) if exe else []
        if not self._hl_models:
            import sys
            self.hl_info.setText(t("hl.missing") + ("" if sys.platform == "win32" else " " + t("hl.install")))
            self.hl_info.setStyleSheet(f"color: {S.AMBER}; background: transparent;")
            self.hl_brand.setEnabled(False)
            self.hl_model.setEnabled(False)
            return
        self.hl_info.setText(t("hl.found", n=len(self._hl_models), ver=H.version(exe) or "rigctld"))
        self.hl_info.setToolTip(exe)
        self.hl_info.setStyleSheet(f"color: {S.MUTED}; background: transparent;")
        cur = next((m for m in self._hl_models if m.num == int(getattr(cfg, "cat_hamlib_model", 0) or 0)), None)
        self.hl_brand.blockSignals(True)
        self.hl_brand.clear()
        self.hl_brand.addItems(H.brands(self._hl_models))
        if cur:
            self.hl_brand.setCurrentText(cur.mfg)
        else:
            self.hl_brand.setCurrentIndex(-1)
        self.hl_brand.blockSignals(False)
        self._hl_fill_models(self.hl_brand.currentText(), keep=True)

    def _hl_fill_models(self, brand: str, keep: bool = False):
        from modules import hamlib as H
        if not self._hl_models:
            return
        cur = int(getattr(self._core.cfg, "cat_hamlib_model", 0) or 0)
        self.hl_model.blockSignals(True)
        self.hl_model.clear()
        for m in H.models_of(self._hl_models, brand):
            self.hl_model.addItem(m.model + ("" if m.status == "Stable" else f"  · {m.status.lower()}"), m.num)
        i = self.hl_model.findData(cur)
        self.hl_model.setCurrentIndex(i if i >= 0 else (-1 if keep else 0))
        self.hl_model.blockSignals(False)
        if not keep:
            self._hl_pick()

    def _hl_pick(self, *_):
        num = self.hl_model.currentData()
        m = next((m for m in self._hl_models or [] if m.num == num), None)
        if m is None:
            return
        cfg = self._core.cfg
        if cfg.cat_hamlib_model == m.num:
            return
        cfg.cat_hamlib_model, cfg.cat_hamlib_name = m.num, m.name
        self._apply_timer.start()

    def _preset(self, rtype, baud, bits, par, stop):
        c = self._core.cfg
        c.cat_radio_type, c.cat_baud, c.cat_databits, c.cat_parity, c.cat_stopbits = rtype, baud, bits, par, stop
        for a in ("cat_radio_type", "cat_baud", "cat_databits", "cat_parity", "cat_stopbits"):
            self._refresh_editor(a)
        self._sync_enabled()
        self._apply_timer.start()

    def _extra_sources(self, lay):
        from .sources_page import SourcesPanel
        self.sources = SourcesPanel(self._core)
        lay.addWidget(self.sources)

    def _extra_theme_actions(self, lay):
        des = QPushButton(t("set6.designer"))
        des.clicked.connect(self._designer)
        rst = QPushButton(t("set6.restart"))
        rst.clicked.connect(lambda: self._window.restart_app() if hasattr(self._window, "restart_app") else None)
        self._buttons(lay, des, rst)
        n = label(t("set6.theme_note"), S.ui_font(12), S.MUTED)
        n.setWordWrap(True)
        lay.addWidget(n)

    def _designer(self):
        from modules import theme_engine as te
        from modules.theme_designer import ThemeDesignerDialog
        c = self._core.cfg
        start = c.custom_theme if c.theme == "custom" and c.custom_theme else te.palette_for(c.theme, c.custom_theme)
        dlg = ThemeDesignerDialog(start)

        def accepted():
            c.custom_theme = dlg.palette()
            c.theme = "custom"
            self._refresh_editor("theme")
            self._apply_timer.start()
        dlg.accepted.connect(accepted)
        from .sheet import open_sheet
        open_sheet(self, dlg, dlg.windowTitle() or "Theme designer", size=(900, 760))

    # ── profielen ─────────────────────────────────────────────────────────────
    def _extra_profiles(self, lay):
        from modules.profiel_manager import ProfileManager
        new = QHBoxLayout()
        self.prof_name = QLineEdit()
        self.prof_name.setPlaceholderText(t("set6.prof_new"))
        save = QPushButton(t("set6.prof_save"))
        save.setObjectName("primary")
        save.clicked.connect(self._save_profile)
        new.addWidget(self.prof_name, 1)
        new.addWidget(save)
        lay.addLayout(new)
        names = ProfileManager.list_named_profiles()
        if not names:
            lay.addWidget(label(t("set6.prof_none"), S.ui_font(12), S.MUTED))
        for name in names:
            row = QHBoxLayout()
            row.addWidget(label(name, S.ui_font(14), S.TEXT), 1)
            for txt, fn, obj in ((t("set6.prof_load"), self._load_profile, "primary"),
                                 (t("set6.prof_over"), self._overwrite_profile, ""),
                                 (t("set6.prof_del"), self._delete_profile, "danger")):
                b = QPushButton(txt)
                if obj:
                    b.setObjectName(obj)
                b.clicked.connect(lambda _=False, n=name, f=fn: f(n))
                row.addWidget(b)
            lay.addLayout(row)
        d = QPushButton(t("set6.prof_default"))
        d.clicked.connect(lambda: self._say_saved("default", ProfileManager.set_default_profile(*self._profile_state())))
        r = QPushButton(t("set6.prof_reset"))
        r.clicked.connect(self._reset_default)
        self._buttons(lay, d, r)

    def _profile_state(self):
        """(instellingen, venster) zoals ze nu zijn — wat een profiel bewaart."""
        layout = self._window.current_layout_dict() if hasattr(self._window, "current_layout_dict") else {}
        return asdict(self._core.cfg), layout

    def _apply_profile(self, config: dict, layout: dict):
        from modules.config import migrate_lightning_zones
        c = self._core.cfg
        for k, v in migrate_lightning_zones(config or {}).items():
            if hasattr(c, k) and k not in ("layouts", "dialog_geometries"):
                setattr(c, k, v)
        self._core.apply_settings(c)
        save_config(c)
        if getattr(self, "_open_cfg", None) is not None:      # een geladen profiel blijft, ook bij Sluiten zonder opslaan
            self._open_cfg = asdict(c)
        for view in getattr(self._window, "views", {}).values():
            if hasattr(view, "apply_saved_panels"):
                view.apply_saved_panels()
        if layout and hasattr(self._window, "apply_layout_dict"):
            self._window.apply_layout_dict(layout)
        self.show_tab(self.current)

    def _save_profile(self):
        from modules.profiel_manager import ProfileManager
        name = self.prof_name.text().strip()
        if not name:
            return
        ok = ProfileManager.save_profile(name, *self._profile_state())
        self._say_saved(name, ok)
        if ok:
            self.show_tab(self.current)

    def _load_profile(self, name: str):
        from modules.profiel_manager import ProfileManager
        p = ProfileManager.get_profile(name)
        if p:
            self._apply_profile(p.config, p.layout)
            self._say(t("set6.prof_loaded", name=name))

    def _overwrite_profile(self, name: str):
        from modules.profiel_manager import ProfileManager
        self._say_saved(name, ProfileManager.update_profile(name, *self._profile_state()))

    def _delete_profile(self, name: str):
        from modules.profiel_manager import ProfileManager
        if QMessageBox.question(self, t("set6.prof_del"), tr("prof.delete_q", name=name)) \
                == QMessageBox.StandardButton.Yes:
            ProfileManager.delete_profile(name)
            self.show_tab(self.current)

    def _reset_default(self):
        from modules.profiel_manager import ProfileManager
        res = ProfileManager.reset_to_default()
        if res:
            self._apply_profile(*res)

    def _say_saved(self, name: str, ok: bool):
        self._say(t("set6.prof_saved", name=name) if ok else tr("prof.save_failed", name=name))

    def _say(self, text: str):
        self.status.setText(text)
        QTimer.singleShot(3000, self, lambda: self.status.setText(""))

    # ── over ──────────────────────────────────────────────────────────────────
    def _extra_version(self, lay):
        from modules.version import VERSION_LABEL
        lay.addWidget(label(f"HAMIOS {VERSION_LABEL}", S.display_font(18), S.TEXT))
        lay.addWidget(label(tr("set.about.dev_line"), S.ui_font(12), S.MUTED))
        self.upd = label(t("set6.update_unknown"), S.ui_font(13), S.TEXT_2)
        lay.addWidget(self.upd)
        b = QPushButton(t("set6.check_update"))
        b.clicked.connect(self._check_update)
        self._buttons(lay, b)

    def _check_update(self):
        from modules import version as V
        self.upd.setText("…")

        def run():
            pub = V.fetch_published_version()
            new = V.newer_version(pub) if pub else ""
            QTimer.singleShot(0, self, lambda: self.upd.setText(
                t("set6.update_new", v=new) if new else (t("set6.up_to_date") if pub else t("set6.update_unknown"))))
        threading.Thread(target=run, daemon=True).start()

    def _extra_deps(self, lay):
        from modules.settings_dialog import _check_dep
        for pkg in ("PySide6", "numpy", "pyserial", "websocket-client", "timezonefinder"):
            ok = _check_dep(pkg) if pkg != "numpy" else _has("numpy")
            lay.addWidget(label(("✔  " if ok else "✕  ") + pkg, S.mono_font(12), S.GREEN if ok else S.RED))

    def _extra_licenses(self, lay):
        """Open-sourcecomponenten en hun licenties: klein en ingetogen, helemaal onderaan."""
        from modules.credits import html
        lb = QLabel(f"{t('lic.lead')}<br>{html(S.MUTED)}")
        lb.setTextFormat(Qt.TextFormat.RichText)
        lb.setOpenExternalLinks(True)
        lb.setWordWrap(True)
        lb.setFont(S.ui_font(10))
        lb.setStyleSheet(f"color: {S.MUTED}; background: transparent;")
        self.lic_label = lb
        lay.addWidget(lb)

    def _extra_disclaimer(self, lay):
        """Aansprakelijkheid: klein en ingetogen, helemaal onderaan Over."""
        lb = label(t("disc.text"), S.ui_font(10), S.MUTED)
        lb.setWordWrap(True)
        self.disc_label = lb
        lay.addWidget(lb)

    def _extra_files(self, lay):
        from modules.startup import file_status
        for info in file_status():
            ok, optional = info["exists"], info.get("optional", False)
            mark = "✔" if ok else "–" if optional else "✕"
            txt = f"{mark}  {info['name']}" + (f"  ·  {info['size_kb']} KB" if ok else "")
            lb = label(txt, S.mono_font(11), S.TEXT_2 if ok else S.MUTED if optional else S.RED)
            lb.setToolTip(info["path"])
            lay.addWidget(lb)


def _has(mod: str) -> bool:
    try:
        __import__(mod)
        return True
    except ImportError:
        return False
