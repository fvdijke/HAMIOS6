"""Which antenna port of the radio goes with which band (set in Settings › CAT).

Only a check: when a frequency is tuned or picked through CAT and the radio's antenna port is
not the one set for that band, HAMIOS shows a warning. It never switches the antenna itself.
"""
from __future__ import annotations

from .band_colors import band_of_khz

BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m", "4m", "2m", "70cm")
PORTS = (1, 2)


def band_of_hz(hz: int | float) -> str:
    return band_of_khz((hz or 0) / 1000)


def expected(cfg, hz: int | float) -> int | None:
    """Antenna port set for the band of this frequency, or None (band not set)."""
    v = (getattr(cfg, "cat_band_antenna", None) or {}).get(band_of_hz(hz))
    try:
        return int(v) if v else None
    except (TypeError, ValueError):
        return None


def mismatch(cfg, hz: int | float, actual: int | None) -> tuple[str, int] | None:
    """(band, expected port) when the radio's port is known and differs from the one set; else None."""
    want = expected(cfg, hz)
    if want is None or not actual or int(actual) == want:
        return None
    return band_of_hz(hz), want
