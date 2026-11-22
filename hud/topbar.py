"""
HAMIOS 6 — bovenbalk (op elk scherm).

Merk, status-chip, één regel briefing, zoekveld (Ctrl K), meldingenbel met
teller, UTC-klok en het tandwiel naar Instellingen.
"""

from __future__ import annotations

from datetime import datetime, timezone

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QLabel

from . import style as S
from .glass import GlassPanel, IconButton, IconMark, icon, label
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
    alerts_requested   = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(S.TOPBAR_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 0, 10, 0)
        lay.setSpacing(12)

        lay.addWidget(IconMark("bolt", 18, S.ACCENT))
        lay.addWidget(label("HAMIOS 6", S.display_font(17), S.TEXT))

        self.chip = _Chip("—", S.MUTED, "rgba(255,255,255,0.06)")
        lay.addWidget(self.chip, 0, Qt.AlignmentFlag.AlignVCenter)

        self.summary = label(t("top.summary.none"), S.ui_font(14), S.TEXT_2)
        self.summary.setMinimumWidth(80)
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        lay.addWidget(self.summary, 1)

        self.search = QLineEdit()
        self.search.setPlaceholderText(t("top.search") + "   Ctrl K")
        self.search.setFixedSize(250, 36)
        self.search.setFocusPolicy(Qt.FocusPolicy.ClickFocus)   # alleen via klik of Ctrl K
        self.search.setFont(S.ui_font(13))
        self.search.setStyleSheet(
            "QLineEdit { color: %s; background: rgba(255,255,255,0.05);"
            " border: 1px solid rgba(255,255,255,0.10); border-radius: 10px; padding: 0 10px; }"
            "QLineEdit:focus { border-color: %s; }" % (S.TEXT, S.ACCENT))
        self.search.returnPressed.connect(lambda: self.search_requested.emit(self.search.text()))
        lay.addWidget(self.search)

        self.bell = IconButton(icon("bell"), t("top.alerts"))
        self.bell.clicked.connect(self.alerts_requested)
        lay.addWidget(self.bell)

        self.clock = label("", S.mono_font(14, QFont.Weight.DemiBold), S.TEXT)
        lay.addWidget(self.clock)

        self.gear = IconButton(icon("gear"), t("top.settings"))
        self.gear.clicked.connect(self.settings_requested)
        lay.addWidget(self.gear)

        self._tick()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)

    # ── publieke API ──────────────────────────────────────────────────────────
    def set_status(self, text: str, level: str = "good"):
        colors = {"good": (S.GREEN, "#0f2a1b"), "fair": (S.AMBER, "#2a220f"),
                  "poor": (S.RED, "#2a1414"), "none": (S.MUTED, "rgba(255,255,255,0.06)")}
        fg, bg = colors.get(level, colors["none"])
        self.chip.setText(text)
        self.chip.set_colors(fg, bg)

    def set_summary(self, text: str):
        self.summary.setText(text)
        self.summary.setToolTip(text)

    def set_alert_count(self, n: int):
        self.bell.set_badge(str(n) if n > 0 else "")

    def focus_search(self):
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()

    def _tick(self):
        now = datetime.now(timezone.utc)
        self.clock.setText(now.strftime("%H:%M") + " UTC")
