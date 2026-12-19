"""
HAMIOS 6 — Listen view: frequentielijsten om naar te luisteren (zoals de mock-up).

Links een glaspaneel met drie tabbladen, elk met zoeken, filters en een tabel
met Tune per regel:
  • Broadcast (EiBi)   — omroepschema's van eibispace.de, met tijdbalk 'Vandaag'
  • Numbers stations   — SpyStations
  • Digital modes      — FT8/FT4/WSPR/… frequenties per band
Rechts één gedeeld paneel: de gekozen regel (frequentie, feiten, Tune) met ♡
en de favorietenlijst over alle drie de lijsten.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QStackedWidget, QButtonGroup

from . import style as S
from .glass import GlassPanel
from .listen_common import SelectedPanel
from .strings import t


class ListenPage(QWidget):
    backdrop = "blur"
    TABS = ["eibi", "spy", "digital", "image", "user"]
    current = ""

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self.key = "listen"
        self._core = core
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.panel = GlassPanel(self)
        v = QVBoxLayout(self.panel)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(4)
        self.group = QButtonGroup(self)
        self.tab_buttons: dict[str, QPushButton] = {}
        for key in self.TABS:
            b = QPushButton(t(f"listen.{key}"))
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(S.ui_font(13, QFont.Weight.DemiBold))
            b.setFixedHeight(36)
            b.setStyleSheet(f"QPushButton {{ color: {S.TEXT_2}; background: transparent; border: none;"
                            f" border-radius: 9px; padding: 0 16px; }}"
                            f"QPushButton:checked {{ color: {S.ACCENT_INK}; background: {S.ACCENT}; }}"
                            f"QPushButton:hover:!checked {{ background: rgba(255,255,255,0.06); }}")
            b.clicked.connect(lambda _=False, k=key: self.select(k))
            self.group.addButton(b)
            head.addWidget(b)
            self.tab_buttons[key] = b
        # Digital modes: knop naar de decoder (zwevend venster, op elk scherm)
        head.addSpacing(10)
        self.digi_btn = QPushButton(t("digi.open"))
        self.digi_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.digi_btn.setFont(S.ui_font(13, QFont.Weight.DemiBold))
        self.digi_btn.setFixedHeight(36)
        self.digi_btn.setToolTip(t("digi.open_tip"))
        self.digi_btn.setStyleSheet(f"QPushButton {{ color: {S.ACCENT}; background: rgba(255,154,31,0.12);"
                                    " border: 1px solid rgba(255,154,31,0.5); border-radius: 10px; padding: 0 16px; }"
                                    "QPushButton:hover { background: rgba(255,154,31,0.22); }"
                                    "QPushButton:disabled { color: #5c6772; background: rgba(255,255,255,0.02);"
                                    " border-color: rgba(255,255,255,0.06); }")
        self.digi_btn.clicked.connect(self._open_digi)
        self.digi_btn.hide()
        head.addWidget(self.digi_btn)
        head.addStretch(1)
        self.sdr_btn = QPushButton(t("sdr.open"))           # own receiver (floating window, every screen)
        self.sdr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sdr_btn.setFont(S.ui_font(13, QFont.Weight.DemiBold))
        self.sdr_btn.setFixedHeight(36)
        self.sdr_btn.setToolTip(t("sdr.open_tip"))
        self.sdr_btn.setStyleSheet(self.digi_btn.styleSheet())
        self.sdr_btn.clicked.connect(self._open_sdr)
        head.addWidget(self.sdr_btn)
        v.addLayout(head)
        self.stack = QStackedWidget()
        self._built: dict[str, QWidget] = {}
        self._details: dict[str, dict | None] = {}
        v.addWidget(self.stack, 1)

        from . import listen_source as LS
        LS.bind(core.cfg)                                # CAT | SDR per frequency
        self.side = SelectedPanel(core, self)
        from PySide6.QtWidgets import QAbstractItemView
        from .listen_common import set_tune_check
        from .qtutil import on
        from .tune_gate import tune_gate
        gate = tune_gate(core.cat)
        # Decoder: alleen grijs als CAT uit staat in de instellingen. Hij heeft
        # alleen geluid nodig; zonder antwoordende radio is alleen de frequentie onbekend.
        self._cat = core.cat
        core.cat.state_changed.connect(self._digi_btn_state)
        self._digi_btn_state()
        set_tune_check(lambda: gate.ok)                  # Tune-knoppen in de lijsten grijs zonder radio
        from .tuned import BUS
        BUS.changed.connect(self._repaint_lists)         # tuned elsewhere: green button in the list too
        LS.BUS.changed.connect(self._repaint_lists)      # a CAT | SDR switch changed
        on(self, gate.changed, lambda _ok: [w.viewport().update()
                                            for w in self.findChildren(QAbstractItemView)])
        self.side.tune.connect(self._tune)
        self.side.fav_picked.connect(self._fav)
        self.side.set_status_fn(self._fav_status)
        # Het EiBi-tabblad pas bouwen als Luisteren voor het eerst in beeld komt
        # (prepare_show): het grote schema laden kost bij het opstarten ~0,4 s
        self.tab_buttons["eibi"].setChecked(True)
        # ... en anders even na het opstarten, als het rustig is: dan opent Luisteren
        # de eerste keer net zo vlot als voorheen
        from PySide6.QtCore import QTimer
        QTimer.singleShot(6000, self, self.prepare_show)

    def prepare_show(self):
        if not self._built:
            self.select(self.current or "eibi")

    def showEvent(self, ev):
        self.prepare_show()                              # ook als het scherm niet via het venster komt
        super().showEvent(ev)

    # ── tabbladen ─────────────────────────────────────────────────────────────
    def _make(self, key: str) -> QWidget:
        """Lijsten pas bouwen als je het tabblad opent (EiBi laadt een groot bestand)."""
        if key == "eibi":
            from .eibi_view import EibiView
            w = EibiView(self._core)
            self.eibi = w
        elif key == "spy":
            from .listen_views import SpyView
            w = SpyView(self._core)
        elif key == "image":
            from .listen_views import PictureView
            w = PictureView(self._core)
        elif key == "user":
            from .listen_views import UserView
            w = UserView(self._core)
        else:
            from .listen_views import DigitalView
            w = DigitalView(self._core)
        w.picked.connect(lambda d, k=key: self._picked(k, d))
        w.tune.connect(self._tune)
        return w

    def view(self, key: str) -> QWidget:
        if key not in self._built:
            w = self._make(key)
            self._built[key] = w
            self.stack.addWidget(w)
        return self._built[key]

    def select(self, key: str):
        if key not in self.TABS:
            key = "eibi"
        self.stack.setCurrentWidget(self.view(key))
        for k, b in self.tab_buttons.items():
            b.setChecked(k == key)
        self.current = key
        self.digi_btn.setVisible(key in ("digital", "image"))
        self.side.set_detail(self._details.get(key))
        self.side.say("")
        self.side.refresh_favs()
        self._place()

    def _digi_btn_state(self, *_):
        on = getattr(self._cat, "state", "off") != "off"
        self.digi_btn.setEnabled(on)
        self.digi_btn.setCursor(Qt.CursorShape.PointingHandCursor if on else Qt.CursorShape.ArrowCursor)
        self.digi_btn.setToolTip(t("digi.open_tip") if on else t("digi.need_cat"))

    def _open_digi(self):
        win = self.window()
        if hasattr(win, "open_digi"):
            win.open_digi()

    def _open_sdr(self):
        win = self.window()
        if hasattr(win, "open_sdr"):
            win.open_sdr()

    # ── kiezen, afstemmen, favorieten ────────────────────────────────────────
    def _picked(self, key: str, d: dict):
        self._details[key] = d
        fav = d.get("fav") or {}
        win = self.window()
        if key in ("digital", "image") and fav.get("khz") and hasattr(win, "digi_pick"):
            hz = fav.get("dial_hz") or int(round(float(fav["khz"]) * 1000))
            win.digi_pick(int(hz), fav.get("mode", ""), fav.get("radio", ""))                         # decoder follows
        if key == self.current:
            self.side.set_detail(d)
            self.side.say("")

    def _repaint_lists(self):
        from PySide6.QtWidgets import QAbstractItemView
        for w in self.findChildren(QAbstractItemView):
            w.viewport().update()

    def _tune(self, hz: int, mode: str, what: str):
        from . import listen_source as LS
        if LS.source_for(hz) == LS.SDR:                  # this frequency listens through the SDR window
            win = self.window()
            ok, msg = win.sdr_tune(int(hz), mode or "") if hasattr(win, "sdr_tune") else (False, "")
        else:
            ok, msg = self._core.tune(int(hz), mode or None)
            if ok:
                LS.set_active(LS.CAT)
        from PySide6.QtWidgets import QAbstractItemView
        from .listen_common import set_tuned
        set_tuned(hz if ok else None)                    # Tune-knop van die regel staat 'aan'
        for w in self.findChildren(QAbstractItemView):
            w.viewport().update()
        f = f"{hz / 1000:g} kHz {mode}".strip()
        if ok is None:
            self.side.say(t("bands.no_cat"), S.AMBER)
        elif ok:
            self.side.say(t("listen.tuned_to", f=f), S.GREEN)
        else:
            self.side.say(t("con.tune_failed") + (f": {msg}" if msg else ""), S.RED)

    def _fav(self, fav: dict):
        key = fav.get("tab") or "eibi"
        self.select(key)
        d = self.view(key).show_fav(fav)
        if d is None:                                   # niet (meer) in de lijst: toch afstemmen kunnen
            k = float(fav.get("khz", 0))
            d = {"big": f"{k:g} kHz", "name": fav.get("name", ""),
                 "tunes": [(t("listen.tune_khz", khz=f"{k:g}", mode=fav.get("mode", "")),
                            int(round(k * 1000)), fav.get("mode", ""))], "fav": fav}
        self._picked(key, d)

    def _fav_status(self, fav: dict):
        key = fav.get("tab") or "eibi"
        if key == "eibi" and "eibi" not in self._built:
            return None                                  # grote lijst nog niet geladen
        try:
            return self.view(key).status_for(fav)
        except Exception:
            return None

    # ── indeling ──────────────────────────────────────────────────────────────
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._place()

    def _place(self):
        sw = S.CATBAR_W
        self.panel.setGeometry(0, 0, self.width() - sw - S.GAP, self.height())
        self.side.setGeometry(self.width() - sw, 0, sw, self.height())
