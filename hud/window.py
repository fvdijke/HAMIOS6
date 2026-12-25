"""
HAMIOS 6 — hoofdvenster met de Focus HUD.

Opbouw (van achter naar voor):
  core.map        de echte wereldkaart (v5-MapView met alle lagen) — zichtbaar
                  achter schermen met backdrop "map" (Map, straks Sats)
  MapBackdrop     vervaagde momentopname van die kaart, achter de andere schermen
  views           zes schermen in een QStackedWidget, in het inhoudsvlak
  TopBar          linksboven, over de volle breedte min de CAT-balk
  CatBar          rechtsboven (op de Console verborgen: daar zit de volledige radio)
  Dock            onderaan in het midden; rechts de knoppen van het actieve scherm

Zonder Core (tests, of als de kaart niet kan laden) toont het venster de
statische kaartafbeelding en voor elk scherm de plaatshouder.

Sneltoetsen: Ctrl+1…6 kiest een scherm, Ctrl+K springt naar het zoekveld.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QRect, Signal, QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget, QStackedWidget

from modules.config import save_config
from modules.i18n import tr
from modules.version import VERSION_LABEL

from .qtutil import on
from . import map_styles as MS
from . import style as S
from .backdrop import MapBackdrop
from .cat_controller import CatController
from .catbar import CatBar
from .dock import Dock, VIEWS
from .glass import GlassPanel
from .topbar import TopBar
from .views import create_view

_LEVEL_CHIP = {0: "poor", 1: "fair", 2: "good", 3: "good"}



class _CatPill(GlassPanel):
    """Console: '● CAT · FT-950 · 38400 Bd' en een knop CAT log (zoals de mock-up)."""

    log_requested = Signal()

    def __init__(self, cat, cfg, parent=None):
        from PySide6.QtWidgets import QHBoxLayout, QPushButton
        from .glass import label
        from .strings import t
        super().__init__(parent)
        self._cat, self._cfg = cat, cfg
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 0, 12, 0)
        h.setSpacing(10)
        self.text = label("", S.ui_font(12), S.TEXT_2)
        self.text.setTextFormat(Qt.TextFormat.RichText)
        h.addWidget(self.text, 1)
        b = QPushButton(t("con.cat_log"))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFixedHeight(32)
        b.setStyleSheet(f"QPushButton {{ color: {S.TEXT}; background: transparent; border: 1px solid"
                        f" rgba(255,255,255,0.12); border-radius: 8px; padding: 0 10px; }}"
                        f"QPushButton:hover {{ border-color: {S.ACCENT}; }}")
        b.clicked.connect(self.log_requested)
        h.addWidget(b)
        cat.state_changed.connect(lambda _s: self.refresh())
        self.refresh()

    def refresh(self):
        from .strings import t
        online = self._cat.state == "online"
        dot = S.GREEN_DOT if online else S.MUTED
        baud = getattr(self._cfg, "cat_baud", "")
        name = self._cat.radio_name or "CAT"
        if online:
            body = f"CAT · {name} · {baud} Bd"
        else:
            body = f"CAT · {name} · " + {"off": t("con.cat_short_off"), "connecting": t("cat.connecting"),
                                         "offline": t("cat.offline"), "lost": t("cat.lost")}.get(self._cat.state, "")
        self.text.setText(f"<span style='color:{dot}'>●</span>&nbsp;&nbsp;{body}")
        self.text.setToolTip(t("con.connect_hint") if not online else "")


def share_mask(page: QWidget, region) -> None:
    """Een kaartscherm laat muis-acties naar de kaart door via zijn masker.

    De QStackedWidget erboven moet hetzelfde masker krijgen, anders vangt die
    de muis af en werken hover (landprefixen), klikken en zoomen op de kaart niet.
    """
    st = page.parentWidget()
    if st is None or not hasattr(st, "currentWidget") or st.currentWidget() is not page:
        return
    if region.isEmpty():
        st.clearMask()
    else:
        st.setMask(region)

class HudWindow(QMainWindow):
    view_changed = Signal(str)

    def __init__(self, cfg, cat: CatController | None = None, core=None, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QApplication
        S.apply_app_font(QApplication.instance())
        from .tooltips import install as _install_tips
        _install_tips()                      # leesbare tooltips overal
        self.cfg = cfg
        self.core = core
        self.setWindowTitle(f"HAMIOS {VERSION_LABEL}")
        self.setMinimumSize(1280, 800)
        self.cat = cat or CatController(cfg, self)

        root = QWidget()
        root.setStyleSheet(f"background: {S.BG};")
        self.setCentralWidget(root)
        self._root = root

        self.map = None
        if core is not None:
            self.map = core.map
            self.map.setParent(root)
            self.map.setBackgroundBrush(QColor(S.BG))
        self.backdrop = MapBackdrop(root)

        self.stack = QStackedWidget(root)
        self.stack.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.stack.setStyleSheet("background: transparent;")
        self.views: dict[str, QWidget] = {}
        for key in VIEWS:
            v = self._make_view(key)
            self.views[key] = v
            self.stack.addWidget(v)

        self.topbar = TopBar(root)
        self.catbar = CatBar(self.cat, cfg, root)
        self.cat_pill = _CatPill(self.cat, cfg, root)     # Console: kleine CAT-regel (mock-up)
        self.cat_pill.log_requested.connect(lambda: self.views["console"]._open_log()
                                            if "console" in self.views else None)
        self.cat_pill.hide()
        self.dock = Dock(root)

        self.dock.view_selected.connect(self.show_view)
        self.overview_popup = None
        if core is not None:
            from .overview_popup import OverviewPopup
            self.overview_popup = OverviewPopup(core, root)
            self.overview_popup.closed.connect(lambda: self.dock.overview.setChecked(False))
            self.overview_popup.resized.connect(self._layout)
            from .movable import make_movable          # verslepen; sluiten blijft de eigen knop
            make_movable(self.overview_popup, "win.overview", cfg,       # greep + kruisje zoals de andere panelen
                         self.overview_popup.hide_popup, self._layout)
            self.dock.overview_toggled.connect(self._toggle_overview)
        else:
            self.dock.overview.hide()
        self.digi_window = None
        self.sdr_window = None
        self.ft950_window = None
        self.digi_map = None                     # the decoder's own map (hud/digi_map.py)
        self._digi_pick = None                 # (hz, mode) picked in Listen › Digital modes                          # FT8/FT4-decoder: pas bouwen bij openen
        self.catbar.open_console.connect(lambda: self.dock.select("console"))
        self.topbar.alerts_requested.connect(self._on_alerts)
        from .topbar import WinControls
        self.winctl = WinControls(root)
        self.winctl.help_requested.connect(lambda: self.open_help())
        self.winctl.settings_requested.connect(self._open_menu)
        self.winctl.fullscreen_requested.connect(self.toggle_fullscreen)
        self.winctl.exit_requested.connect(self.confirm_exit)

        self.settings = self.alerts_popup = self.news_card = None
        from .help_page import HelpScreen
        self.help = HelpScreen(root)
        self.help.closed.connect(self._settings_closed)
        self._antenna_proc = None
        if core is not None:
            from .alerts_popup import AlertsPopup
            from .settings_page import SettingsScreen
            self.settings = SettingsScreen(core, self, root)
            self.settings.closed.connect(self._settings_closed)
            self.settings.resized.connect(self._layout)
            self.alerts_popup = AlertsPopup(core, root)
            core.language_changed.connect(self._on_language)
            self._start_lang = getattr(cfg, "language", "en")
            self._asked_lang = None
            core.advice_updated.connect(self._on_advice)
            on(self, core.alerts.changed, lambda: self.topbar.set_alert_count(core.alerts.unread))
            core.map_style_changed.connect(self._on_map_style)
            core.update_available.connect(self.topbar.set_update)
            from .news_card import NewsCard
            self.news_card = NewsCard(root)
            self.news_card.shown.connect(core.news_shown)
            self.news_card.resized.connect(self._layout)
            core.news_available.connect(self.news_card.set_news)
            self._on_map_style(core.map.style)
            core.qth_changed.connect(self.topbar.set_qth)
            self.topbar.set_qth(core.cfg.qth_lat, core.cfg.qth_lon)
            core.data_mgr.next_refresh_changed.connect(self.topbar.set_next_refresh)

        for i, key in enumerate(VIEWS, start=1):
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, activated=lambda k=key: self.dock.select(k))
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.topbar.focus_search)
        QShortcut(QKeySequence("F1"), self, activated=self.open_help)
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_fullscreen)

        self.current = ""
        start = getattr(cfg, "start_view", "map") or "map"      # opstarten: standaard de Kaart
        self.dock.select(start if start in VIEWS else "map")

    def _make_view(self, key: str) -> QWidget:
        # Meteen in de stapel bouwen: een kant-en-klaar scherm achteraf inhangen laat
        # Qt de stijl van álle onderdelen opnieuw bepalen (app-stylesheet) — trager opstarten
        par = self.stack
        if self.core is not None:
            if key == "map":
                from .map_page import MapPage
                return MapPage(self.core, par)
            if key == "bands":
                from .bands_page import BandsPage
                return BandsPage(self.core, par)
            if key == "console":
                from .console_page import ConsolePage
                page = ConsolePage(self.core, par)
                page.ft950_requested.connect(self.open_ft950)
                return page
            if key == "sats":
                from .sats_page import SatsPage
                return SatsPage(self.core, par)
            if key == "listen":
                from .listen_page import ListenPage
                return ListenPage(self.core, par)
            if key == "space":
                from .space_page import SpacePage
                return SpacePage(self.core, par)
        return create_view(key, par)

    # ── schermen ──────────────────────────────────────────────────────────────
    def show_view(self, key: str):
        view = self.views[key]
        mode = getattr(view, "backdrop", "blur")
        if mode == "sharp" and self.map is not None:
            mode = "map"                       # scherpe kaart = de echte kaart
        if mode == "map" and self.map is None:
            mode = "sharp"                     # geen Core: statische kaart
        if mode == "blur" and self.map is not None and (self.map.isVisible()
                                                         or getattr(self, "_backdrop_stale", False)):
            self.backdrop.set_source(self.map.grab())
        if mode == "blur":
            self._backdrop_stale = False
        # Eén tekenbeurt voor de hele wissel: geen tussenbeelden met half verplaatste
        # panelen (en op een 4K-scherm veel sneller dan elke stap apart tekenen)
        self._root.setUpdatesEnabled(False)
        try:
            self._switch_to(key, view, mode)
        finally:
            self._root.setUpdatesEnabled(True)
            self._root.update()
        self.view_changed.emit(key)

    def _switch_to(self, key: str, view, mode: str):
        if hasattr(view, "prepare_show"):
            view.prepare_show()                       # panelen al op hun plek vóór het tonen
        self.stack.setCurrentWidget(view)
        share_mask(view, view.mask())
        if self.map is not None:
            self.map.setVisible(mode == "map")
        self.backdrop.setVisible(mode != "map")
        self.backdrop.set_mode("blur" if mode == "blur" else "sharp")
        self.catbar.setVisible(key != "console")
        self.cat_pill.setVisible(key == "console")
        self.dock.set_panel_buttons(view.dock_buttons() if hasattr(view, "dock_buttons") else {})
        self.current = key
        if getattr(self.cfg, "hud_view", "") != key:
            self.cfg.hud_view = key
        self._layout()

    def open_digi(self):
        """Decoder openen (knop in Luisteren › Digital modes)."""
        if self.core is None:
            return
        if self.digi_window is None:
            from .digi_window import DigiWindow
            from .movable import make_movable
            self.digi_window = DigiWindow(self.core, self.cat, self._root)
            make_movable(self.digi_window, "win.digi", self.cfg, self.digi_window.hide_window, self._layout)
            self.digi_window.closed.connect(self._layout)
            self.digi_window.map_toggle.connect(self._digi_map_toggle)
            self.digi_window.closed.connect(self._digi_map_close)       # decoder closed: its map too
        if self._digi_pick is not None:
            self.digi_window.set_station(*self._digi_pick)
        self.digi_window.open()                  # stays on the list; its own map is one click away (◱ Map)
        self.digi_window.set_map_open(self.digi_map is not None and not self.digi_map.isHidden())
        self._layout()
        self.digi_window.setFocus()

    def open_decoder(self, hz: int, mode: str, rx_mode: str = ""):
        """The decoder in this mode for a frequency picked elsewhere (Sats › SSTV from space). When the
        decoder listens to the SDR, that is tuned too (rx_mode); the radio is left alone."""
        from . import listen_source as LS
        if self.sdr_window is not None and LS.active() == LS.SDR and LS.engine() is not None:
            self.sdr_window.tune_external(int(hz), rx_mode or mode)
        self._digi_pick = (int(hz), mode)
        self.open_digi()
        from .movable import bring_to_front
        bring_to_front(self.digi_window)

    def open_sdr(self):
        """SDR window (button in Listen): own receiver, floating above every view."""
        if self.core is None:
            return
        if self.sdr_window is None:
            from .sdr_window import SdrWindow
            from .movable import make_movable
            self.sdr_window = SdrWindow(self.core, self._root)
            make_movable(self.sdr_window, "win.sdr", self.cfg, self.sdr_window.hide_window, self._layout)
            self.sdr_window.closed.connect(self._layout)
        self.sdr_window.open()
        self._layout()
        self.sdr_window.raise_()
        self.sdr_window.setFocus()

    def open_ft950(self):
        """Front panel of the FT-950 (Console › FT-950): a real window, also for a second screen."""
        if self.ft950_window is None:
            from .ft950_window import Ft950Window
            self.ft950_window = Ft950Window(self.cfg, self.cat)
        self.ft950_window.open()

    def sdr_tune(self, hz: int, mode: str = "") -> tuple[bool, str]:
        """Tune through the SDR window (a frequency whose switch says SDR): open it, start the
        receiver if needed, tune and set the mode. The decoders then listen to the SDR."""
        if self.core is None:
            return False, ""
        self.open_sdr()
        ok, msg = self.sdr_window.tune_external(int(hz), mode)
        if ok:
            from . import listen_source as LS
            from .listen_common import set_tuned
            LS.set_active(LS.SDR)
            set_tuned(int(hz))
        return ok, msg

    def _digi_map_toggle(self):
        """Decoder button ◱ Map: the decoder's own map (own layers, apart from the main map)."""
        if self.digi_map is None:
            from .digi_map import DigiMapPanel
            from .movable import make_movable
            self.digi_map = DigiMapPanel(self.core, self.digi_window._layer, self._root)
            make_movable(self.digi_map, "win.digimap", self.cfg, self.digi_map.hide_panel, self._layout)
            self.digi_map.closed.connect(self._layout)
            self.digi_map.closed.connect(lambda: self.digi_window.set_map_open(False))
            self.digi_map.station_clicked.connect(self.digi_window.pick_call)
            self.digi_map.band_toggled.connect(self.digi_window.set_band_shown)
            self.digi_map.keep_changed.connect(self.digi_window.set_keep_minutes)
            self.digi_map.clear_requested.connect(self.digi_window.clear_map)
            self.digi_window.bands_changed.connect(self.digi_map.view.update_legend)
        from .movable import bring_to_front
        if self.digi_map.isHidden():
            self.digi_map.open()
            self.digi_window.set_map_open(True)
            bring_to_front(self.digi_map)                # in front of the decoder, not behind it
        else:
            self.digi_map.hide_panel()
        self._layout()

    def _digi_map_close(self):
        if self.digi_map is not None and not self.digi_map.isHidden():
            self.digi_map.hide_panel()

    def digi_pick(self, hz: int, mode: str, radio: str = ""):
        """Row picked in Listen › Digital modes: the decoder takes its frequency and mode.
        With an open decoder and a radio that answers, the radio tunes there too."""
        self._digi_pick = (int(hz), mode)
        w = self.digi_window
        if w is None:
            return
        w.set_station(int(hz), mode)
        from . import listen_source as LS
        if not w.isVisible() or self.core is None:
            return
        if LS.source_for(hz) == LS.SDR:                        # this frequency listens through the SDR
            self.sdr_tune(int(hz), radio or "USB")
        elif getattr(self.cat, "state", "off") == "online":
            if self.core.tune(int(hz), radio or mode or None)[0]:   # picture modes: the radio mode (USB/LSB/FM)
                LS.set_active(LS.CAT)

    def _toggle_overview(self, on: bool):
        if self.overview_popup is None:
            return
        self.overview_popup.setVisible(on)
        self._layout()
        if on:
            self.overview_popup.setFocus()

    # ── koppelingen met de kern ───────────────────────────────────────────────
    def _on_advice(self, adv):
        from modules.advice_panel import _region
        lvl = tr(f"adv.level.{adv.level}")
        self.topbar.set_status(lvl, _LEVEL_CHIP.get(adv.level, "none"))
        if adv.recs:
            r = adv.recs[0]
            text = tr("adv.verdict", level=lvl, band=r.band, region=_region(r.region))
        else:
            text = tr("adv.verdict_none", level=lvl)
        events = [tr(e.key, **e.params) for e in adv.events if e.level in ("red", "amber")][:1]
        self.topbar.set_summary("  ·  ".join([text] + events))

    def _on_alerts(self):
        if self.alerts_popup is not None:
            self.alerts_popup.toggle()
            self._layout()

    # ── menu achter het tandwiel ──────────────────────────────────────────────
    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showMaximized()
        else:
            self.showFullScreen()

    def ask(self, title: str, question: str, yes: str, no: str, on_yes, danger: bool = False):
        """Ja/nee-vraag als HUD-sheet in het venster (nooit een los Windows-venster,
        dat achter het gemaximaliseerde venster kan vallen: dan lijkt HAMIOS te hangen)."""
        from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QVBoxLayout
        from .glass import label
        from .sheet import open_sheet
        dlg = QDialog()
        v = QVBoxLayout(dlg)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(16)
        msg = label(question, S.ui_font(15), S.TEXT)
        msg.setWordWrap(True)
        v.addWidget(msg)
        row = QHBoxLayout()
        row.addStretch(1)
        b_no = QPushButton(no)
        b_no.clicked.connect(dlg.reject)
        b_yes = QPushButton(yes)
        if danger:
            b_yes.setObjectName("danger")              # rood (stijl staat in de sheet)
        b_yes.setDefault(True)
        b_yes.clicked.connect(dlg.accept)
        row.addWidget(b_no)
        row.addWidget(b_yes)
        v.addLayout(row)
        dlg.accepted.connect(on_yes)
        return open_sheet(self, dlg, title, size=(480, 210))

    def confirm_exit(self):
        """Rode knop: eerst vragen (HUD-sheet), dan pas afsluiten."""
        from .strings import t
        self.ask(t("exit.title"), t("exit.question"), t("exit.yes"), t("exit.no"), self.close, danger=True)

    def _open_menu(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QMenu
        from .strings import t
        m = QMenu(self)
        m.setStyleSheet(
            f"QMenu {{ background: rgba(12,16,22,0.97); color: {S.TEXT};"
            f" border: 1px solid rgba(255,255,255,0.12); border-radius: 10px; padding: 6px; }}"
            f"QMenu::item {{ padding: 8px 22px 8px 14px; border-radius: 6px; }}"
            f"QMenu::item:selected {{ background: rgba(255,154,31,0.18); color: {S.ACCENT}; }}"
            f"QMenu::separator {{ height: 1px; background: rgba(255,255,255,0.1); margin: 4px 8px; }}")
        m.setFont(S.ui_font(13))
        m.addAction(t("menu.settings"), self.open_settings)
        m.addAction(t("menu.help"), self.open_help)
        if self._antenna_exe() is not None:          # macOS/Linux: pas als die geport is
            m.addAction(t("menu.antenna"), self.open_antenna_designer)
        m.addSeparator()
        m.addAction(t("menu.fullscreen"),
                    lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen())
        g = self.winctl.gear
        m.exec(g.mapToGlobal(QPoint(g.width() - m.sizeHint().width(), g.height() + 6)))

    def _open_sheet(self, sheet, *args):
        """Instellingen of Help: vervaagde kaart erachter, dock weg."""
        for other in (self.settings, self.help, self.alerts_popup):
            if other is not None and other is not sheet:
                other.hide()
        if self.map is not None and self.map.isVisible():
            self.backdrop.set_source(self.map.grab())
        self.stack.hide()
        if self.map is not None:
            self.map.hide()
        self.backdrop.show()
        self.backdrop.set_mode("blur")
        self.dock.hide()
        sheet.open_sheet(*args)
        self._layout()

    def open_settings(self):
        if self.settings is not None:
            self._open_sheet(self.settings)

    def _settings_closed(self):
        if any(s is not None and not s.isHidden() for s in (self.settings, self.help)):
            return
        self.stack.show()
        self.dock.show()
        self.show_view(self.current or "map")
        if self.core is not None:
            QTimer.singleShot(0, self, self._ask_language_restart)   # na het terugkeren naar het scherm

    def open_help(self, topic: str | None = None):
        self._open_sheet(self.help, topic)

    @staticmethod
    def _antenna_exe():
        """Pad naar de Antenna Designer voor dit systeem (None: nog niet voor macOS/Linux)."""
        import sys
        from modules._appdir import APP_DIR
        from .osinfo import antenna_designer_path
        return antenna_designer_path(getattr(sys, "_MEIPASS", APP_DIR))

    def open_antenna_designer(self):
        """De HAM Antenna Designer (eigen programma, eigen venster), zoals in v5."""
        import os
        import subprocess
        from modules.i18n import get_language
        if self._antenna_proc is not None and self._antenna_proc.poll() is None:
            return
        exe = self._antenna_exe()
        if exe is None:
            return
        try:
            self._antenna_proc = subprocess.Popen([exe, "--lang", get_language()],
                                                  cwd=os.path.dirname(exe))
        except OSError as e:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "HAM Antenna Designer", tr("ant.start_failed", exe=exe, e=e))

    def _on_language(self, _lang: str):
        """Taal gewijzigd: na het sluiten van Instellingen één keer vragen of
        HAMIOS opnieuw moet starten (niet midden in het instellingenscherm)."""
        if self.settings is not None and not self.settings.isHidden():
            return                                   # _settings_closed vraagt het straks
        self._ask_language_restart()

    def _ask_language_restart(self):
        from .strings import t
        lang = getattr(self.cfg, "language", "en")
        if lang == self._start_lang or lang == self._asked_lang:
            return                                   # terug naar de starttaal, of al gevraagd
        self._asked_lang = lang
        self.ask(t("lang.title"), t("lang.restart"), t("lang.restart_now"), t("lang.later"),
                 self.restart_app)

    def restart_app(self):
        """Netjes afsluiten en opnieuw starten (taal, thema)."""
        import os
        import sys
        from PySide6.QtCore import QProcess, QProcessEnvironment
        from PySide6.QtWidgets import QApplication
        self.close()
        if getattr(sys, "frozen", False):
            prog, args = sys.executable, sys.argv[1:]
        else:
            prog, args = sys.executable, [os.path.abspath(sys.argv[0])] + sys.argv[1:]
        proc = QProcess()
        proc.setProgram(prog)
        proc.setArguments(args)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYINSTALLER_RESET_ENVIRONMENT", "1")
        proc.setProcessEnvironment(env)
        proc.startDetached()
        QApplication.quit()

    # ── profielen (v5-instellingen → Lay-out) ─────────────────────────────────
    def current_layout_dict(self) -> dict:
        g = self.geometry()
        return {"__window__": [g.x(), g.y(), g.width(), g.height()],
                "__hud__": {"view": self.current}}

    def apply_layout_dict(self, layout: dict):
        win = layout.get("__window__")
        if win and len(win) >= 4:
            self.setGeometry(*(int(v) for v in win[:4]))
        view = (layout.get("__hud__") or {}).get("view")
        if view in self.views:
            self.dock.select(view)

    def panel_transparency(self) -> int:
        """Doorzichtigheid van de glaspanelen in % (eigen instelling, anders per kaartstijl)."""
        t = int(getattr(self.cfg, "panel_transparency", -1))
        if t >= 0:
            return t
        style = self.map.style if self.map is not None else "classic"
        return round(100 * (1 - MS.GLASS_ALPHA.get(style, 200) / 255))

    def apply_glass(self):
        """Instellingen → Kaart → Doorzichtigheid panelen (of de waarde van de kaartstijl)."""
        S.GLASS_FILL.setAlpha(max(0, min(255, round(255 * (1 - self.panel_transparency() / 100)))))
        self._root.update()

    def _on_map_style(self, style: str):
        t = int(getattr(self.cfg, "panel_transparency", -1))
        a = MS.GLASS_ALPHA.get(style, 200) if t < 0 else round(255 * (1 - t / 100))
        S.GLASS_FILL.setAlpha(a)
        if self.map is not None and not self.backdrop.isHidden():
            if self.isVisible():
                self.backdrop.set_source(self.map.grab())
            else:
                # Tijdens het opbouwen: de opname pas maken als een vervaagd scherm
                # hem nodig heeft (show_view) — bij starten op de Kaart nooit (~0,3 s)
                self._backdrop_stale = True
        self._root.update()

    # ── indeling ──────────────────────────────────────────────────────────────
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._layout()

    def _layout(self):
        r = self._root.rect()
        m = S.MARGIN
        if self.map is not None:
            self.map.setGeometry(r)
        self.backdrop.setGeometry(r)
        cat_visible = not self.catbar.isHidden() or not self.cat_pill.isHidden()
        wc = self.winctl.width()
        self.winctl.move(r.width() - m - wc, m)                     # helemaal rechts
        right_edge = r.width() - m - wc - S.GAP                     # CAT-balk links daarvan
        top_w = right_edge - m - ((S.CATBAR_W + S.GAP) if cat_visible else 0)
        self.topbar.setGeometry(m, m, max(400, top_w), S.TOPBAR_H)
        self.catbar.move(right_edge - S.CATBAR_W, m)
        self.cat_pill.setGeometry(right_edge - S.CATBAR_W, m, S.CATBAR_W, S.TOPBAR_H)
        dw = self.dock.fit_width(r.width() - 2 * m)
        self.dock.setGeometry((r.width() - dw) // 2, r.height() - m - S.DOCK_H, dw, S.DOCK_H)
        top = m + S.TOPBAR_H + m
        bottom = r.height() - m - S.DOCK_H - m
        self.stack.setGeometry(QRect(m, top, r.width() - 2 * m, max(100, bottom - top)))
        for sheet in (self.settings, self.help):
            if sheet is not None and not sheet.isHidden():
                sw = r.width() - 2 * m
                sh = r.height() - top - m
                if sheet is self.settings:
                    sw = min(sw, S.SETTINGS_MAX_W)          # compact, gecentreerd
                    sh = min(sh, sheet.preferred_height(sw))  # zo hoog als de inhoud
                sheet.setGeometry(QRect((r.width() - sw) // 2, top, sw, sh))
        op = self.overview_popup
        if op is not None and not op.isHidden():
            ow = min(1180, r.width() - 2 * m)
            size = op._mover.saved_size() if getattr(op, "_mover", None) else None
            if size:                                     # eigen formaat: meteen, niet eerst de standaardbreedte
                ow = max(1, min(size[0], r.width()))     # (heen en weer springen liet HAMIOS vastlopen)
                oh = max(1, min(size[1], r.height()))
            else:
                oh = max(140, min(op.preferred_height(ow), bottom - top))   # zo hoog als de kaartjes
            op.setGeometry((r.width() - ow) // 2, r.height() - m - S.DOCK_H - S.GAP - oh, ow, oh)
            from .movable import apply_pos
            apply_pos(op)                                # versleept: eigen plek (binnen het venster)
        dw_ = getattr(self, "digi_window", None)
        if dw_ is not None and not dw_.isHidden():
            size = dw_._mover.saved_size() if getattr(dw_, "_mover", None) else None
            ww = min(820, r.width() - 2 * m)
            wh = min(820, bottom - top)
            if size:
                ww, wh = max(1, min(size[0], r.width())), max(1, min(size[1], r.height()))
            dw_.setGeometry(m, top, ww, wh)
            from .movable import apply_pos
            apply_pos(dw_)
        sw_ = getattr(self, "sdr_window", None)
        if sw_ is not None and not sw_.isHidden():
            size = sw_._mover.saved_size() if getattr(sw_, "_mover", None) else None
            ww, wh = min(1320, r.width() - 2 * m), min(880, bottom - top)
            if size:
                ww, wh = max(1, min(size[0], r.width())), max(1, min(size[1], r.height()))
            sw_.setGeometry((r.width() - ww) // 2, top, ww, wh)
            from .movable import apply_pos
            apply_pos(sw_)
        dm_ = getattr(self, "digi_map", None)
        if dm_ is not None and not dm_.isHidden():
            size = dm_._mover.saved_size() if getattr(dm_, "_mover", None) else None
            x0 = m
            if dw_ is not None and not dw_.isHidden():               # next to the decoder, if it fits
                x0 = min(dw_.geometry().right() + S.GAP, max(m, r.width() - m - 420))
            mw, mh = max(420, r.width() - m - x0), max(300, bottom - top)
            if size:
                mw, mh = max(1, min(size[0], r.width())), max(1, min(size[1], r.height()))
            dm_.setGeometry(x0, top, mw, mh)
            from .movable import apply_pos
            apply_pos(dm_)
        if self.alerts_popup is not None and not self.alerts_popup.isHidden():
            pw = 440
            right = right_edge - ((S.CATBAR_W + S.GAP) if cat_visible else 0)
            self.alerts_popup.setGeometry(right - pw, top, pw, min(560, bottom - top))
        if self.news_card is not None and not self.news_card.isHidden():
            self.news_card.place(r.width() // 2, self.dock.y() - S.GAP, r.width() - 2 * m)
        layers = None
        for vk in ("map", "sats"):                       # Lagen-paneel van het huidige scherm bovenop
            lp = getattr(self.views.get(vk), "layers", None)
            if lp is not None and lp.parentWidget() is self._root and not lp.isHidden():
                layers = lp
        floats = [self.overview_popup, getattr(self, "digi_window", None), getattr(self, "digi_map", None),
                  getattr(self, "sdr_window", None)]
        front = getattr(self._root, "_front_panel", None)
        if front in floats:                              # clicked last: on top of the other panels
            floats.remove(front)
            floats.append(front)
        for w in (self.stack, self.topbar, self.catbar, self.cat_pill, self.winctl, self.dock, *floats, layers,
                  self.settings, self.help, self.alerts_popup):
            if w is not None:
                w.raise_()
        from .sheet import HudSheet
        for sh in self._root.findChildren(HudSheet, options=Qt.FindChildOption.FindDirectChildrenOnly):
            sh.raise_()                                  # een open v5-dialoog blijft bovenaan
        if self.news_card is not None:
            self.news_card.raise_()                      # nieuws staat altijd voorop

    def closeEvent(self, ev):
        """Afsluiten moet direct reageren: eerst bewaren en het venster weg, dan pas
        stoppen — zonder te wachten op downloads of de radio."""
        import datetime as _dt
        import threading
        if self.ft950_window is not None:
            self.ft950_window.close()                    # keeps its place and ends a transmission from there
        self.cfg.last_session = _dt.datetime.now().strftime("%d %b %H:%M")
        save_config(self.cfg)
        if getattr(self, "digi_window", None) is not None:
            self.digi_window.rx.stop()                   # geluidskaart vrijgeven
        if getattr(self, "sdr_window", None) is not None:
            self.sdr_window.stop()                       # ontvanger en geluid vrijgeven
        self.hide()
        QApplication.processEvents()
        # CAT: COM-poort netjes sluiten, maar hooguit 1 s wachten (lopende vraag aan de radio)
        t = threading.Thread(target=lambda: self.cat.stop(wait=True), daemon=True, name="stop-cat")
        t.start()
        t.join(1.0)
        if self.core is not None:
            self.core.stop(wait=False)
        super().closeEvent(ev)
