"""
HAMIOS 6 — amateurbanden: frequentie → band, en band omhoog/omlaag.

Pure Python (geen Qt), zodat het los te testen is. De CAT-balk gebruikt dit
voor de bandnaam bij de frequentie en voor de knoppen band ‹ en ›.
Een band onthoudt de laatst gebruikte frequentie (zoals de band stack van een
radio); zonder geheugen springt hij naar de FT8-frequentie van die band.
"""

from __future__ import annotations

# (naam, ondergrens Hz, bovengrens Hz, standaardfrequentie Hz) — IARU regio 1,
# ruim genomen zodat ook regio 2/3-segmenten herkend worden.
BANDS: list[tuple[str, int, int, int]] = [
    ("160m",   1_800_000,   2_000_000,   1_840_000),
    ("80m",    3_500_000,   4_000_000,   3_573_000),
    ("60m",    5_250_000,   5_450_000,   5_357_000),
    ("40m",    7_000_000,   7_300_000,   7_074_000),
    ("30m",   10_100_000,  10_150_000,  10_136_000),
    ("20m",   14_000_000,  14_350_000,  14_074_000),
    ("17m",   18_068_000,  18_168_000,  18_100_000),
    ("15m",   21_000_000,  21_450_000,  21_074_000),
    ("12m",   24_890_000,  24_990_000,  24_915_000),
    ("10m",   28_000_000,  29_700_000,  28_074_000),
    ("6m",    50_000_000,  54_000_000,  50_313_000),
    ("2m",   144_000_000, 148_000_000, 144_174_000),
    ("70cm", 430_000_000, 440_000_000, 432_174_000),
]

_NAMES = [b[0] for b in BANDS]


def band_of(freq_hz: int | None) -> str:
    """Bandnaam bij een frequentie, of "" buiten de amateurbanden."""
    if not freq_hz or freq_hz <= 0:
        return ""
    for name, lo, hi, _ in BANDS:
        if lo <= freq_hz <= hi:
            return name
    return ""


def default_freq(band: str) -> int:
    for name, _, _, f in BANDS:
        if name == band:
            return f
    raise KeyError(band)


def format_freq(freq_hz: int | None) -> tuple[str, str]:
    """('28.074', '.000') — MHz met kHz, en de Hz-rest apart (lichter getoond)."""
    if not freq_hz or freq_hz <= 0:
        return "—", ""
    mhz, rest = divmod(int(freq_hz), 1_000_000)
    khz, hz = divmod(rest, 1000)
    return f"{mhz}.{khz:03d}", f".{hz:03d}"


class BandStack:
    """Onthoudt per band de laatst gebruikte frequentie."""

    def __init__(self, memory: dict[str, int] | None = None):
        self.memory: dict[str, int] = dict(memory or {})

    def remember(self, freq_hz: int | None):
        band = band_of(freq_hz)
        if band:
            self.memory[band] = int(freq_hz)

    def step(self, freq_hz: int | None, direction: int) -> int:
        """Frequentie op de volgende (direction=+1) of vorige (-1) band.

        Buiten een amateurband: de dichtstbijzijnde band in die richting.
        Aan de rand blijft hij op de eerste/laatste band.
        """
        band = band_of(freq_hz)
        if band:
            idx = _NAMES.index(band) + (1 if direction > 0 else -1)
        else:
            f = freq_hz or 0
            if direction > 0:
                idx = next((i for i, b in enumerate(BANDS) if b[1] > f), len(BANDS) - 1)
            else:
                idx = next((i for i in range(len(BANDS) - 1, -1, -1) if BANDS[i][2] < f), 0)
        idx = max(0, min(len(BANDS) - 1, idx))
        name = _NAMES[idx]
        return self.memory.get(name, default_freq(name))
