"""
HAMIOS 6 — one colour per amateur band, for the whole app.

Band charts, propagation advice, band history, DX spots and PSK reports on the map, meteor
scatter, the decoder (band column, chips, map dots, paths, legend): all take their colour here.
Before, there were six palettes; the DX-spot scale even gave 60m the colour of 40m and 6m … 70cm
one purple.
"""

from __future__ import annotations

BAND_COLORS: dict[str, str] = {
    "2200m": "#8d6e63", "630m": "#a1887f",
    "160m": "#9575cd", "80m": "#5c6bc0", "60m": "#42a5f5", "40m": "#26c6da", "30m": "#26a69a",
    "20m": "#66bb6a", "17m": "#d4e157", "15m": "#ffca28", "12m": "#ffa726", "10m": "#ef5350",
    "6m": "#ec407a", "4m": "#6fe3a1", "2m": "#c9a2ff", "1.25m": "#ff9ac8", "70cm": "#ff8a8a",
    "23cm": "#bcaaa4",
}
NO_BAND = "#9be7ff"        # frequency unknown or outside the bands

# (name, from kHz, to kHz): IARU/ITU allocations, wide enough for every region
BAND_RANGES = [
    ("2200m", 135, 138), ("630m", 472, 479), ("160m", 1800, 2000), ("80m", 3500, 4000),
    ("60m", 5250, 5450), ("40m", 7000, 7300), ("30m", 10100, 10150), ("20m", 14000, 14350),
    ("17m", 18068, 18168), ("15m", 21000, 21450), ("12m", 24890, 24990), ("10m", 28000, 29700),
    ("6m", 50000, 54000), ("4m", 70000, 70500), ("2m", 144000, 148000), ("1.25m", 222000, 225000),
    ("70cm", 420000, 450000), ("23cm", 1240000, 1300000),
]


def band_color(band: str | None) -> str:
    """'#rrggbb' (lower case, as QColor.name()) of a band name like '20m'."""
    return BAND_COLORS.get(band or "", NO_BAND)


def band_of_khz(khz: float | None) -> str:
    """Band name of a frequency in kHz; '' outside the bands."""
    k = khz or 0
    return next((n for n, a, b in BAND_RANGES if a <= k <= b), "")


def band_color_khz(khz: float | None) -> str:
    """Colour of a frequency in kHz. Just outside a band (a spot a few kHz off) → the nearest band
    below 30 MHz, so a DX spot never goes without colour."""
    b = band_of_khz(khz)
    if b:
        return band_color(b)
    k = khz or 0
    if 1500 <= k < 30000:
        near = min(BAND_RANGES[:12], key=lambda r: min(abs(k - r[1]), abs(k - r[2])))
        return band_color(near[0])
    return NO_BAND


def color_combo(cb):
    """A band QComboBox: every item and the chosen band in the band's colour."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor
    for i in range(cb.count()):
        b = cb.itemText(i).split()[0] if cb.itemText(i) else ""
        if b in BAND_COLORS:
            cb.setItemData(i, QColor(BAND_COLORS[b]), Qt.ItemDataRole.ForegroundRole)
    base = cb.styleSheet()

    def paint(text: str):
        b = text.split()[0] if text else ""
        cb.setStyleSheet(base + (f" QComboBox {{ color: {BAND_COLORS[b]}; }}" if b in BAND_COLORS else ""))

    cb.currentTextChanged.connect(paint)
    paint(cb.currentText())


def open_color(pct: float):
    """Kleur van een vakje in een 24-uursrooster (kans dat de band open is)."""
    from PySide6.QtGui import QColor
    if pct >= 60:
        return QColor("#2E7D32")
    if pct >= 30:
        return QColor("#F9A825")
    if pct >= 1:
        return QColor("#B71C1C")
    return QColor("#1A1C1F")
