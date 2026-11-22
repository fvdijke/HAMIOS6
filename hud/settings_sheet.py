"""
HAMIOS 6 — Instellingen als glazen blad over het scherm.

Het blad bevat het volledige v5-instellingenvenster (Station, Kaart, Bliksem,
Meldingen, CAT + rotor, Bronnen, Lay-out/thema's/profielen, Over — alles live
toegepast) plus een eigen tabblad "HAMIOS 6" vooraan: kaartstijl, "volg thema"
en het scherm waarmee HAMIOS 6 start.

Het v5-venster geeft bij elke wijziging een config door; Core.apply_settings
neemt die waarden over in het éne gedeelde config-object.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QEvent, QObject
from PySide6.QtGui import QFont, QColor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QRadioButton,
                               QButtonGroup, QCheckBox, QComboBox, QLabel)

from . import map_styles as MS
from . import style as S
from .dock import VIEWS
from .glass import GlassPanel, IconButton, caps_label, icon, label
from .strings import t


class HudTab(QWidget):
    """Tabblad 'HAMIOS 6' in de instellingen."""

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        c = core.cfg
        self.setObjectName("hudtab")
        self.setStyleSheet(
            f"QWidget#hudtab {{ background: transparent; }}"
            f"QRadioButton, QCheckBox, QLabel {{ color: {S.TEXT}; font-size: 10pt; background: transparent; }}"
            f"QRadioButton:disabled {{ color: {S.MUTED}; }}"
            f"QComboBox {{ color: {S.TEXT}; font-size: 10pt; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)
        v.addWidget(caps_label(t("layers.style")))
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        self.group = QButtonGroup(self)
        for i, st in enumerate(MS.STYLES):
            rb = QRadioButton(t(f"map.{st}") + ("" if MS.is_available(st) else "  ⬇"))
            rb.setProperty("style_key", st)
            rb.setChecked(st == getattr(c, "map_style", "classic"))
            self.group.addButton(rb)
            grid.addWidget(rb, i // 2, i % 2)
        v.addLayout(grid)
        self.follow = QCheckBox(t("set6.follow"))
        self.follow.setChecked(bool(getattr(c, "map_follow_theme", False)))
        v.addWidget(self.follow)
        note = label(t("set6.style_note"), S.ui_font(12), S.MUTED)
        note.setWordWrap(True)
        v.addWidget(note)
        v.addSpacing(10)
        v.addWidget(caps_label(t("set6.start")))
        row = QHBoxLayout()
        row.addWidget(QLabel(t("set6.start_view")))
        self.start = QComboBox()
        for k in VIEWS:
            self.start.addItem(t(f"view.{k}"), k)
        self.start.setCurrentIndex(max(0, VIEWS.index(getattr(c, "hud_view", "map"))
                                       if getattr(c, "hud_view", "map") in VIEWS else 0))
        row.addWidget(self.start)
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(1)
        self.group.buttonClicked.connect(lambda b: core.set_map_style(b.property("style_key")))
        self.follow.toggled.connect(self._follow)
        self.start.currentIndexChanged.connect(
            lambda _i: setattr(core.cfg, "hud_view", self.start.currentData()))
        self._sync_enabled()

    def _follow(self, on: bool):
        self._core.set_map_style(self._core.cfg.map_style, follow_theme=on)
        self._sync_enabled()

    def _sync_enabled(self):
        for b in self.group.buttons():
            b.setEnabled(not self.follow.isChecked())


class _EscCloses(QObject):
    def __init__(self, sheet):
        super().__init__(sheet)
        self._sheet = sheet

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.KeyPress and ev.key() == Qt.Key.Key_Escape:
            self._sheet.close_sheet()
            return True
        return False


class SettingsSheet(GlassPanel):
    closed = Signal()

    def __init__(self, core, window, parent=None):
        super().__init__(parent, fill=QColor(9, 13, 19, 238), stroke=QColor(255, 255, 255, 30))
        self._core, self._window = core, window
        self.dlg = None
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 14, 16, 12)
        v.setSpacing(8)
        head = QHBoxLayout()
        title = label(t("top.settings"), S.display_font(20), S.TEXT)
        head.addWidget(title)
        head.addStretch(1)
        self.saved = label(t("set6.live"), S.ui_font(12), S.GREEN)
        head.addWidget(self.saved)
        close = IconButton(icon("close"), t("set6.close"), size=34)
        close.clicked.connect(self.close_sheet)
        head.addWidget(close)
        v.addLayout(head)
        self._body = QVBoxLayout()
        v.addLayout(self._body, 1)
        self.hide()

    def open_sheet(self):
        """Maak het v5-venster elke keer vers aan (leest de actuele config)."""
        from modules.settings_dialog import SettingsDialog
        if self.dlg is not None:
            self.dlg.setParent(None)
            self.dlg.deleteLater()
        dlg = SettingsDialog(self._core.cfg, panels={}, mainwindow=self._window, parent=self)
        dlg.setWindowFlags(Qt.WindowType.Widget)
        dlg.setSizeGripEnabled(False)
        # v5 gebruikt 8 pt; in het grote blad iets groter lezen
        dlg.setStyleSheet(dlg.styleSheet() + " QWidget { font-size: 10pt; }"
                          " QTabBar::tab { font-size: 10pt; padding: 6px 14px; }")
        dlg.applied.connect(self._core.apply_settings)
        dlg.finished.connect(lambda _r: self.close_sheet())
        tabs = getattr(dlg, "_tabs", None)
        if tabs is not None:
            tabs.insertTab(0, HudTab(self._core), "◆  HAMIOS 6")
            tabs.setCurrentIndex(0)
        dlg.installEventFilter(_EscCloses(self))
        self._body.addWidget(dlg)
        self.dlg = dlg
        self.show()
        self.raise_()
        dlg.show()

    def close_sheet(self):
        if self.isHidden():
            return
        from modules.config import save_config
        save_config(self._core.cfg)
        self.hide()
        self.closed.emit()
