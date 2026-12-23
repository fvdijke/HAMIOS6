"""
HAMIOS 6 — stijl van de Focus HUD (kleuren, maten, lettertypen).

Alle waarden komen uit de goedgekeurde mock-ups (Design-canvas "HAMIOS 6
interface concepts"). Widgets lezen hier hun kleuren; nergens anders staan
hex-waarden, zodat thema's later op één plek kunnen ingrijpen.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase

from modules.fonts import MONO as FONT_MONO, UI as FONT_UI

# ── Kleuren ───────────────────────────────────────────────────────────────────
BG          = "#04060a"     # achter de kaart
TEXT        = "#e6edf3"
TEXT_2      = "#c3ccd5"     # secundaire tekst
MUTED       = "#8b98a5"     # labels, eenheden
ACCENT      = "#ff9a1f"     # HAMIOS-oranje
ACCENT_INK  = "#1a0f00"     # tekst óp een oranje vlak
CYAN        = "#3fd0ff"
CYAN_LIGHT  = "#9be7ff"
GREEN       = "#6fe3a1"
GREEN_DOT   = "#3ddc84"
AMBER       = "#ffd08a"
RED         = "#ff8a8a"
DANGER      = "#c62828"     # Afsluiten-knop (rood vlak)
DANGER_HOVER = "#e53935"


import modules.theme as _v5_theme
_v5_theme.HUD_GLASS = True          # v5-grafieken/panelen: glas laten doorschijnen

GLASS_FILL   = QColor(9, 13, 19, 190)     # rgba(9,13,19,0.74)
FLOAT_FILL   = QColor(21, 28, 38)          # floating windows (decoder, SDR): opaque, a little lighter than the glass
FLOAT_STROKE = QColor(255, 255, 255, 70)
GLASS_STROKE = QColor(255, 255, 255, 56)  # rgba(255,255,255,0.22): thin, visible edge on every panel (as the decoder)
FIELD_FILL   = QColor(255, 255, 255, 13)  # zoekveld, knoppen
FIELD_STROKE = QColor(255, 255, 255, 26)

# Openheid van een band (gesloten → uitstekend), ook voor de band radar
# Banden: gesloten · matig · goed · uitstekend — zelfde kleuren in de lijst en de radar
LEVEL_COLORS = [RED, AMBER, "#8fe8ff", GREEN]
LEVEL_ALPHA  = [95, 200, 200, 215]      # radar: gesloten rustiger, zodat open banden opvallen

# ── Maten (px) ────────────────────────────────────────────────────────────────
MARGIN       = 24     # afstand tot de vensterrand
GAP          = 16     # ruimte tussen panelen
RADIUS       = 16     # glaspanelen
RADIUS_SMALL = 10     # knoppen, velden
TOPBAR_H     = 56
CATBAR_W     = 364
SIDE_W       = 430     # zijpaneel van de Kaart (iets breder dan de CAT-balk)
DOCK_H       = 72
SETTINGS_MAX_W = 1240   # instellingen: niet over de hele schermbreedte
SPACE_MAX_W  = 1480     # Space-scherm: compact in de breedte
SPACE_WIDE_W = 1880     # idem met een vierde kolom (propagatie-overzicht)
FIELD_MAX_W  = 240      # invoervelden in instellingen


# ── Lettertypen ───────────────────────────────────────────────────────────────
# Voorkeur zoals in de mock-ups; zit het lettertype niet op het systeem, dan
# het standaardlettertype van het systeem (modules/fonts.py).
_UI      = ["Inter", "Segoe UI Variable Text", FONT_UI]
_MONO    = ["JetBrains Mono", "Cascadia Mono", FONT_MONO]
_DISPLAY = ["Space Grotesk", "Bahnschrift", "Segoe UI Semibold", FONT_UI]

_cache: dict[str, str] = {}
_families: set[str] = set()                 # opvragen kost tientallen ms: één keer


def _pick(key: str, choices: list[str]) -> str:
    if key not in _cache:
        if not _families:
            _families.update(QFontDatabase.families())
        _cache[key] = next((c for c in choices if c in _families), choices[-1])
    return _cache[key]


def ui_font(px: int = 14, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont(_pick("ui", _UI))
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def mono_font(px: int = 14, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont(_pick("mono", _MONO))
    f.setPixelSize(px)
    f.setWeight(weight)
    f.setStyleHint(QFont.StyleHint.Monospace)
    return f


def display_font(px: int = 18, weight: QFont.Weight = QFont.Weight.Bold) -> QFont:
    f = QFont(_pick("display", _DISPLAY))
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def apply_app_font(app) -> None:
    """Standaardlettertype van de hele app = HUD-lettertype (9,5 pt). v5-onderdelen
    zonder eigen lettertype krijgen zo dezelfde letter als de HUD."""
    f = QFont(_pick("ui", _UI))
    f.setPointSizeF(9.5)
    app.setFont(f)
    from .osinfo import fix_mac_check_layout
    fix_mac_check_layout(app)               # macOS: vinkjes niet over elkaar; elders niets
