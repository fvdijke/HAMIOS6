"""
Digital modes the receiver knows: their period and the decoder behind them.

Each mode has a T/R period (s) and a cut (s after the period start at which the
audio of that period is complete enough to decode). A mode without a decoder
yet is listed with factory None: the window shows it but cannot pick it.

A decoder is any object with decode(audio_12k) -> list[ftx.Decode]; the
audio starts at the period boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class ModeSpec:
    name: str
    period: float                       # T/R period (s)
    cut: float                          # decode at period start + cut (s)
    factory: Callable[[], object] | None = None

    @property
    def ready(self) -> bool:
        return self.factory is not None


def _ft8():
    from .ftx import Decoder
    return Decoder("FT8")


def _ft4():
    from .ftx import Decoder
    return Decoder("FT4")


def _wspr():
    from .wspr import Decoder
    return Decoder()


def _jt65():
    from .jt65 import Decoder
    return Decoder()


def _jt9():
    from .jt9 import Decoder
    return Decoder()


def _js8():
    from .js8 import Decoder
    return Decoder()


# order = order in the window's mode list
SPECS: dict[str, ModeSpec] = {s.name: s for s in (
    ModeSpec("FT8", 15.0, 14.6, _ft8),
    ModeSpec("FT4", 7.5, 7.3, _ft4),
    ModeSpec("WSPR", 120.0, 114.0, _wspr),
    ModeSpec("JT65", 60.0, 52.0, _jt65),        # 46.8 s from t = 1 s, plus late starters
    ModeSpec("JT9", 60.0, 52.5, _jt9),          # 49.0 s from t = 1 s, plus late starters
    ModeSpec("JS8Call", 15.0, 14.6, _js8),      # Normal submode (FT8 timing)
    ModeSpec("Q65", 60.0, 50.0),
    ModeSpec("MSK144", 15.0, 14.6),
)}


def spec(name: str) -> ModeSpec | None:
    """Mode by name, case-insensitive ('js8call', 'JS8' -> JS8Call)."""
    key = (name or "").strip().upper()
    if key == "JS8":
        key = "JS8CALL"
    return next((s for n, s in SPECS.items() if n.upper() == key), None)


def ready_modes() -> list[str]:
    return [n for n, s in SPECS.items() if s.ready]
