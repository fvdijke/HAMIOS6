"""
HAMIOS 6 — bovenbalk (op elk scherm).

Merk, status-chip, één regel briefing, zoekveld (Ctrl K), meldingenbel met
teller, lokale tijd van de QTH + UTC-klok en het tandwiel naar Instellingen.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QLabel, QPushButton, QSizePolicy

from . import style as S
from .glass import GlassPanel, IconButton, IconMark, icon, label
from .osinfo import shortcut_hint
from .strings import t


class _Chip(QLabel):
    def __init__(self, text: str, fg: str, bg: str, parent=None):
        super().__init__(text, parent)
        self.setFont(S.ui_font(12, QFont.Weight.DemiBold))
        self.set_colors(fg, bg)

    def set_colors(self, fg: str, bg: str):
        self.setStyleSheet(f"color: {fg}; background: {bg}; border-radius: 10px; padding: 3px 9px;")


class TopBar(GlassPanel):
    search_requested   = Signal(str)
    settings_requested = Signal()
    exit_requested     = Signal()
    alerts_requested   = Signal()
    _tz_ready          = Signal(str, float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(S.TOPBAR_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 0, 10, 0)
        lay.setSpacing(12)

        lay.addWidget(IconMark("bolt", 18, S.ACCENT))
        self.brand = label("HAMIOS 6", S.display_font(17), S.TEXT)
        lay.addWidget(self.brand)
        self.update_btn = QPushButton("")              # verschijnt alleen bij een nieuwere versie
        self.update_btn.setFont(S.ui_font(12, QFont.Weight.DemiBold))
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.setStyleSheet(
            f"QPushButton {{ color: {S.ACCENT_INK}; background: {S.GREEN}; border: none;"
            f" border-radius: 10px; padding: 3px 10px; }}"
            f"QPushButton:hover {{ background: #5ef0a0; }}")
        self.update_btn.clicked.connect(self._open_update)
        self.update_btn.hide()
        lay.addWidget(self.update_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.chip = _Chip("—", S.MUTED, "rgba(255,255,255,0.06)")
        lay.addWidget(self.chip, 0, Qt.AlignmentFlag.AlignVCenter)

        self.summary = label(t("top.summary.none"), S.ui_font(14), S.TEXT_2)
        self.summary.setMinimumWidth(80)
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        lay.addWidget(self.summary, 1)

        self.search = QLineEdit()
        self.search.setPlaceholderText(t("top.search") + "   " + shortcut_hint("K"))
        self.search.setFixedSize(250, 36)
        self.search.setFocusPolicy(Qt.FocusPolicy.ClickFocus)   # alleen via klik of Ctrl K
        self.search.setFont(S.ui_font(13))
        self.search.setStyleSheet(
            "QLineEdit { color: %s; background: rgba(255,255,255,0.05);"
            " border: 1px solid rgba(255,255,255,0.10); border-radius: 10px; padding: 0 10px; }"
            "QLineEdit:focus { border-color: %s; }" % (S.TEXT, S.ACCENT))
        self.search.returnPressed.connect(lambda: self.search_requested.emit(self.search.text()))
        lay.addWidget(self.search)

        self.badge = QLabel("")                  # aantal ongelezen meldingen, vóór de bel
        self.badge.setFont(S.ui_font(12, QFont.Weight.Bold))
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setMinimumWidth(24)
        self.badge.setFixedHeight(22)
        self.badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.badge.setStyleSheet(f"color: {S.ACCENT_INK}; background: {S.ACCENT}; border-radius: 11px; padding: 0 7px;")
        self.badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.badge.mousePressEvent = lambda _e: self.alerts_requested.emit()
        self.badge.hide()
        lay.addWidget(self.badge)
        self.bell = IconButton(icon("bell"), t("top.alerts"))
        self.bell.clicked.connect(self.alerts_requested)
        lay.addWidget(self.bell)

        self.local_clock = label("", S.mono_font(13), S.TEXT_2)
        lay.addWidget(self.local_clock)
        self.clock = label("", S.mono_font(14, QFont.Weight.DemiBold), S.TEXT)
        lay.addWidget(self.clock)
        self._local_tz = None
        self._tz_qth = None
        self._next_refresh = -1.0
        self._local_on = False                  # er is een lokale tijd om te tonen
        self._tz_ready.connect(self._on_tz_ready)

        self._tick()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)

    # ── passend maken ─────────────────────────────────────────────────────────
    def _fit(self):
        """Te smal voor alles (klein venster met CAT-balk ernaast)? Dan eerst een smaller zoekveld, daarna
        zonder briefing, merknaam en lokale tijd. Die tijd blijft in de tooltip van de klok, de briefing
        in die van de status-chip."""
        lay = self.layout()
        m = lay.contentsMargins()
        rest = m.left() + m.right() + 18 + lay.spacing()               # marges + bliksem
        for w in (self.update_btn, self.chip, self.badge, self.bell, self.clock):
            if not w.isHidden():
                rest += max(w.sizeHint().width(), w.minimumWidth()) + lay.spacing()
        brand = self.brand.sizeHint().width() + lay.spacing()
        local = self.local_clock.sizeHint().width() + lay.spacing() if self._local_on else 0
        for search, summary, with_brand, with_local in (
                (250, True, True, True), (170, True, True, True), (170, False, True, True),
                (120, False, True, True), (120, False, False, True), (120, False, False, False),
                (80, False, False, False)):
            need = rest + search + (self.summary.minimumWidth() + lay.spacing() if summary else 0) \
                + (brand if with_brand else 0) + (local if with_local else 0)
            if need <= self.width():
                break
        spare = 0 if summary else max(0, self.width() - need)     # zonder briefing krijgt het zoekveld de rest
        self.search.setFixedWidth(min(250, search + spare))
        self.summary.setVisible(summary)
        self.brand.setVisible(with_brand)
        self.local_clock.setVisible(self._local_on and with_local)
        self.chip.setToolTip("" if summary else self.summary.text())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit()

    # ── publieke API ──────────────────────────────────────────────────────────
    def set_status(self, text: str, level: str = "good"):
        colors = {"good": (S.GREEN, "#0f2a1b"), "fair": (S.AMBER, "#2a220f"),
                  "poor": (S.RED, "#2a1414"), "none": (S.MUTED, "rgba(255,255,255,0.06)")}
        fg, bg = colors.get(level, colors["none"])
        self.chip.setText(text)
        self.chip.set_colors(fg, bg)
        self._fit()

    def set_update(self, version: str):
        """Groene knop 'Update x.y.z' naast de naam; klik = downloadpagina."""
        self.update_btn.setText(t("update.button", v=version))
        self.update_btn.setToolTip(t("update.tip", v=version))
        self.update_btn.setVisible(bool(version))
        self._fit()

    def _open_update(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from modules.version import RELEASES_URL
        QDesktopServices.openUrl(QUrl(RELEASES_URL))

    def set_summary(self, text: str):
        self.summary.setText(text)
        self.summary.setToolTip(text)
        self._fit()

    def set_alert_count(self, n: int):
        self.badge.setText(str(n) if n < 100 else "99+")
        self.badge.setVisible(n > 0)
        self._fit()

    def focus_search(self):
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()

    def set_qth(self, lat: float, lon: float):
        """Lokale tijd van de QTH (tijdzone via timezonefinder, net als v5)."""
        key = (round(lat, 2), round(lon, 2))
        if key == self._tz_qth:
            return
        self._tz_qth = key
        from modules.header import tz_name_cached, tz_name_lookup
        name = tz_name_cached(lat, lon)
        if name:
            self._apply_tz(name)
            return

        def work():
            n = tz_name_lookup(lat, lon)
            if n:
                self._tz_ready.emit(n, lat, lon)
        threading.Thread(target=work, daemon=True, name="tz-lookup").start()

    def _on_tz_ready(self, name: str, lat: float, lon: float):
        if (round(lat, 2), round(lon, 2)) == self._tz_qth:
            self._apply_tz(name)

    def _apply_tz(self, name: str):
        try:
            import zoneinfo
            self._local_tz = zoneinfo.ZoneInfo(name)
            if self._tz_qth:
                from modules import qtime as QT
                QT.remember(self._tz_qth[0], self._tz_qth[1], self._local_tz)   # alle tijden meteen goed
        except Exception:
            self._local_tz = None
        self._tick()

    def set_next_refresh(self, when: float):
        """Monotonic-tijdstip van de volgende verversing (0 = uit)."""
        self._next_refresh = when

    def _tick(self):
        now = datetime.now(timezone.utc)
        self.clock.setText(now.strftime("%H:%M") + " UTC")
        if self._local_tz is not None:
            from modules import qtime as QT
            loc = QT.qth_time(now)
            zone = QT.zone_label(now, qth=True)
            self.local_clock.setText(f"{loc.strftime('%H:%M')} {zone}")
            local_on = loc.utcoffset() != now.utcoffset()
        else:
            local_on = False
        if local_on != self._local_on:
            self._local_on = local_on
            self._fit()
        tip = [now.strftime("UTC  %Y-%m-%d  %H:%M:%S")]
        if self._local_tz is not None:
            from modules import qtime as QT
            tip.insert(0, t("top.local") + "  " + QT.qth_time(now).strftime("%Y-%m-%d  %H:%M:%S ")
                       + QT.zone_label(now, qth=True))
        if self._next_refresh > 0:
            m, sec = divmod(int(max(0, self._next_refresh - time.monotonic())), 60)
            tip.append(t("top.refresh_in", t=f"{m}:{sec:02d}"))
        elif self._next_refresh == 0:
            tip.append(t("top.refresh_off"))
        text = "\n".join(tip)
        self.clock.setToolTip(text)
        self.local_clock.setToolTip(text)


class WinControls(GlassPanel):
    """Helemaal rechts: Help · Instellingen · Volledig scherm · Afsluiten (van links naar rechts)."""

    help_requested = Signal()
    settings_requested = Signal()
    fullscreen_requested = Signal()
    exit_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(S.TOPBAR_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 0, 9, 0)
        lay.setSpacing(8)
        self.help_btn = IconButton(icon("help"), t("top.help"))
        self.help_btn.clicked.connect(self.help_requested)
        self.gear = IconButton(icon("gear"), t("top.settings"))
        self.gear.clicked.connect(self.settings_requested)
        self.full = IconButton(icon("expand"), t("top.fullscreen"))
        self.full.clicked.connect(self.fullscreen_requested)
        self.exit_btn = IconButton(icon("power"), t("top.exit"), danger=True)
        self.exit_btn.clicked.connect(self.exit_requested)
        btns = (self.help_btn, self.gear, self.full, self.exit_btn)
        for b in btns:
            lay.addWidget(b)
        self.setFixedWidth(9 + len(btns) * 38 + (len(btns) - 1) * 8 + 9)
