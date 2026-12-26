"""
HAMIOS 6 — de zes schermen.

Fase 0: elk scherm is een doorzichtig vlak met een glaskaart die zegt wat er
komt en in welke fase. In de volgende fasen krijgt elk scherm zijn eigen
module (map_view.py, bands_view.py, …) en wordt hier alleen nog aangemaakt.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout

from . import style as S
from .glass import GlassPanel, caps_label, label
from .strings import t

# scherm → (fase, achtergrond, wat er komt)
PLAN = {
    "map":     (1, "sharp", ["Briefing with recommendations and Tune", "Space weather, lightning and next-pass cards",
                             "Side panel: Spots · WSPR · My signal · Watchlist · Path", "Map layers menu (all v5 overlays)"]),
    "bands":   (2, "blur",  ["Band radar (24 h per band)", "Bands now: status, activity, direction, try, model",
                             "Mode filter, forecast and model panels"]),
    "console": (2, "blur",  ["Full radio panel: VFO A/B, meters, band buttons", "Workable now", "Beam view with rotator",
                             "Selected station, CAT log"]),
    "sats":    (3, "sharp", ["Passes next 24 h with alerts", "Doppler: Tune / Follow", "Sky plot", "Manage satellites (TLE)"]),
    "antennas": (3, "blur", ["Antenna", "3D", "Result"]),
    "listen":  (3, "blur",  ["EiBi broadcast schedule", "Numbers stations", "Digital modes", "Favourites"]),
    "space":   (3, "blur",  ["Solar / ionosphere", "Storm forecast + 27-day outlook", "Charts", "Ionosondes",
                             "Model vs reality"]),
}


class PlaceholderView(QWidget):
    """Doorzichtig scherm met een glaskaart 'wat komt hier'."""

    def __init__(self, key: str, parent=None):
        super().__init__(parent)
        self.key = key
        self.phase, self.backdrop, items = PLAN[key]
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addStretch(1)
        card = GlassPanel()
        card.setFixedWidth(520)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(22, 18, 22, 20)
        cl.setSpacing(8)
        cl.addWidget(caps_label(t(f"view.{key}")))
        cl.addWidget(label(t("view.coming", phase=self.phase), S.display_font(20), S.TEXT))
        cl.addSpacing(6)
        cl.addWidget(caps_label(t("view.coming.what")))
        for it in items:
            cl.addWidget(label("•  " + it, S.ui_font(14), S.TEXT_2))
        outer.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(2)


def create_view(key: str, parent=None) -> QWidget:
    return PlaceholderView(key, parent)
