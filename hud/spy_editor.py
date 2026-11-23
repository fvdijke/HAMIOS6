"""
HAMIOS 6 — eigen nummerstation toevoegen (HUD-sheet).

Een formulier met naam, land, frequenties (kHz, gescheiden door komma of
spatie), mode, actief, schema en beschrijving. Het station komt in
config/hamios_spy_stations.json (dezelfde lijst als in v5) met "custom": true,
zodat alleen eigen stations weer verwijderd kunnen worden.
"""

from __future__ import annotations

import json
import os
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from . import style as S
from .glass import label
from .strings import t

MODES = ["AM", "USB", "LSB", "CW", "AM/USB", "FM", "FAX", "RTTY", "Digital"]


def spy_file() -> str:
    from modules.spy_dialog import _SPY_FILE
    return _SPY_FILE


def parse_freqs(text: str) -> list[str]:
    """'4625, 5448.5 6998' → ['4625 kHz', '5448.5 kHz', '6998 kHz'] (ongeldige weg)."""
    out = []
    for part in re.split(r"[,\s;]+", text.strip()):
        part = part.lower().replace("khz", "").strip()
        if not part:
            continue
        try:
            k = float(part.replace(",", "."))
        except ValueError:
            continue
        if 1 <= k <= 60000:
            out.append(f"{k:g} kHz")
    return out


def load_raw() -> list:
    from modules.spy_dialog import _load_stations
    return list(_load_stations())


def save_raw(stations: list):
    path = spy_file()
    tmp = path + ".tmp"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(stations, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def add_station(st: dict) -> None:
    stations = load_raw()
    stations.append(dict(st, custom=True))
    save_raw(stations)


def remove_station(name: str) -> bool:
    stations = load_raw()
    keep = [s for s in stations if not (s.get("custom") and s.get("name") == name)]
    if len(keep) == len(stations):
        return False
    save_raw(keep)
    return True


class SpyEditor(QDialog):
    """Formulier 'Station toevoegen' (wordt als HUD-sheet getoond)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result_station: dict | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(12)
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.name = QLineEdit()
        self.name.setPlaceholderText("E07 (English Man)")
        self.country = QLineEdit()
        self.freqs = QLineEdit()
        self.freqs.setPlaceholderText("4625, 5448, 6998")
        self.mode = QComboBox()
        self.mode.addItems(MODES)
        self.mode.setEditable(True)
        self.active = QCheckBox(t("spyed.active"))
        self.active.setChecked(True)
        self.schedule = QLineEdit()
        self.schedule.setPlaceholderText(t("spyed.schedule_ph"))
        self.info = QPlainTextEdit()
        self.info.setFixedHeight(90)
        self.info.setStyleSheet(f"QPlainTextEdit {{ color: {S.TEXT}; background: rgba(255,255,255,0.05);"
                                " border: 1px solid rgba(255,255,255,0.10); border-radius: 6px; padding: 4px; }"
                                f"QPlainTextEdit:focus {{ border-color: {S.ACCENT}; }}")
        for key, w in (("name", self.name), ("country", self.country), ("freqs", self.freqs),
                       ("mode", self.mode), ("", self.active), ("schedule", self.schedule), ("info", self.info)):
            lb = label(t(f"spyed.{key}") if key else "", S.ui_font(13), S.TEXT_2)
            form.addRow(lb, w)
        v.addLayout(form)
        self.msg = label("", S.ui_font(12), S.RED)
        v.addWidget(self.msg)
        v.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton(t("set6.close"))
        cancel.clicked.connect(self.reject)
        ok = QPushButton(t("spyed.add"))
        ok.setDefault(True)
        ok.setFont(S.ui_font(13, QFont.Weight.DemiBold))
        ok.clicked.connect(self._ok)
        row.addWidget(cancel)
        row.addWidget(ok)
        v.addLayout(row)
        self.setStyleSheet("QLineEdit, QComboBox, QPlainTextEdit { min-height: 30px; padding: 2px 8px; }")

    def _ok(self):
        name = self.name.text().strip()
        freqs = parse_freqs(self.freqs.text())
        if not name:
            self.msg.setText(t("spyed.need_name"))
            return
        if not freqs:
            self.msg.setText(t("spyed.need_freq"))
            return
        existing = {s.get("name") for s in load_raw()}
        if name in existing:
            self.msg.setText(t("spyed.exists"))
            return
        self.result_station = {
            "name": name, "country": self.country.text().strip(), "frequencies": freqs,
            "mode": self.mode.currentText().strip() or "USB", "active": self.active.isChecked(),
            "schedule": self.schedule.text().strip(), "info": self.info.toPlainText().strip(),
        }
        add_station(self.result_station)
        self.accept()
