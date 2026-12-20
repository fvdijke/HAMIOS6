"""Which antenna port of the radio goes with which frequency.

Two levels: a port picked for one frequency (ANT 1/2 in a Listen list, cfg.freq_antenna) and, for every other
frequency, the port set for its band (Settings › CAT, cfg.cat_band_antenna). A port saved for the frequency
is switched to when that frequency is tuned through CAT; the band setting only gives a warning.
"""
from __future__ import annotations

from .band_colors import band_of_khz

BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m", "4m", "2m", "70cm")
PORTS = (1, 2)


def band_of_hz(hz: int | float) -> str:
    return band_of_khz((hz or 0) / 1000)


def _key(hz) -> str:
    return str(int(round(float(hz or 0))))


def for_freq(cfg, hz: int | float) -> int | None:
    """Port saved for exactly this frequency (ANT button in a Listen list), or None."""
    v = (getattr(cfg, "freq_antenna", None) or {}).get(_key(hz))
    try:
        return int(v) if v else None
    except (TypeError, ValueError):
        return None


def remember(cfg, hz: int | float, port: int | None):
    """Save (or with None forget) the port for this frequency."""
    d = dict(getattr(cfg, "freq_antenna", None) or {})
    if port:
        d[_key(hz)] = int(port)
    else:
        d.pop(_key(hz), None)
    cfg.freq_antenna = d


def expected(cfg, hz: int | float) -> int | None:
    """Antenna port for this frequency: the one saved for it, else the one set for its band, else None."""
    own = for_freq(cfg, hz)
    if own:
        return own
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
