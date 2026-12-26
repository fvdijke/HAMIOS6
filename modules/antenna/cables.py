"""Cables: loss at 10 and 100 MHz (dB per 100 m), velocity factor and where the numbers were checked.

checked: "ok" = both losses and the velocity factor read in the maker's datasheet; "part" = one of them, the
rest converted from other frequencies; "no" = no datasheet found, common values. In between and beyond, the
loss follows k1·√f + k2·f (copper and insulation).
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Cable:
    name: str
    z0: int
    vf: float
    db10: float
    db100: float
    inside: str                 # solid | foam | ptfe | air | open
    thin: bool
    checked: str
    source: str

    def loss100(self, f: float) -> float:
        """Matched loss in dB per 100 m at f MHz."""
        a, b = math.sqrt(10), 10.
        k2 = (self.db100 / b - self.db10 / a) / (100 / b - 10 / a)
        k2 = min(max(k2, 0), self.db10 / 10)
        k1 = (self.db10 - k2 * 10) / a if f <= 10 else (self.db100 - k2 * 100) / b
        if 10 < f < 100:                                  # through both numbers of the datasheet
            t = math.log10(f) - 1
            k1 = (self.db10 - k2 * 10) / a * (1 - t) + (self.db100 - k2 * 100) / b * t
        return max(k1, 0) * math.sqrt(f) + k2 * f


CABLES = [Cable(*r) for r in (
    ('RG-58/U', 50, 0.66, 3.61, 12.47, 'solid', True, 'ok', 'Belden 8240'),
    ('RG-58 C/U', 50, 0.66, 4.6, 16.1, 'solid', True, 'ok', 'Belden 8262'),
    ('RG-58 Foam', 50, 0.76, 4.3, 14.8, 'foam', True, 'ok', 'Belden 8219'),
    ('RG-59', 75, 0.66, 3.6, 11.2, 'solid', True, 'no', ''),
    ('RG-59 Foam', 75, 0.8, 3.0, 9.8, 'foam', True, 'no', ''),
    ('RG-8/U', 50, 0.66, 2.0, 6.2, 'solid', False, 'ok', 'Belden 8237'),
    ('RG-8X (Mini-8)', 50, 0.82, 3.0, 10.2, 'foam', False, 'ok', 'Belden 9258'),
    ('RG-213/U', 50, 0.66, 1.8, 6.2, 'solid', False, 'ok', 'Belden 8267'),
    ('RG-214/U', 50, 0.66, 1.8, 6.2, 'solid', False, 'ok', 'Belden 8268'),
    ('RG-142', 50, 0.7, 3.6, 12.5, 'ptfe', True, 'ok', 'Belden 83242'),
    ('RG-174', 50, 0.66, 10.8, 27.6, 'solid', True, 'ok', 'Belden 8216'),
    ('RG-179', 75, 0.7, 17.4, 32.8, 'ptfe', True, 'ok', 'Belden 83264'),
    ('RG-188', 50, 0.7, 8.9, 27.2, 'ptfe', True, 'ok', 'Belden 83269'),
    ('RG-316', 50, 0.7, 8.9, 27.2, 'ptfe', True, 'ok', 'Belden 83284'),
    ('Aircell 5', 50, 0.82, 2.93, 9.4, 'foam', True, 'ok', 'SSB-Electronic'),
    ('Aircell 7', 50, 0.83, 2.2, 6.28, 'foam', False, 'ok', 'SSB-Electronic'),
    ('Aircom Plus', 50, 0.83, 1.2, 3.8, 'foam', False, 'ok', 'SSB-Electronic'),
    ('Ecoflex 10', 50, 0.85, 1.14, 3.8, 'foam', False, 'ok', 'SSB-Electronic'),
    ('Ecoflex 15', 50, 0.85, 0.86, 2.81, 'foam', False, 'ok', 'SSB-Electronic'),
    ('Ecoflex 10 Plus', 50, 0.85, 1.14, 3.8, 'foam', False, 'ok', 'SSB-Electronic'),
    ('Hyperflex 5', 50, 0.87, 2.63, 8.02, 'foam', True, 'ok', 'Messi & Paoloni'),
    ('Hyperflex 7', 50, 0.84, 2.3, 7.0, 'foam', False, 'no', ''),
    ('Hyperflex 10', 50, 0.87, 1.34, 3.95, 'foam', False, 'ok', 'Messi & Paoloni'),
    ('H-155', 50, 0.8, 3.4, 9.1, 'foam', False, 'ok', 'Belden'),
    ('H-2000 Flex', 50, 0.83, 1.3, 4.4, 'foam', False, 'part', 'Belden'),
    ('H-1000', 50, 0.83, 1.3, 4.3, 'foam', False, 'ok', 'Belden'),
    ('Belden 9913', 50, 0.84, 1.6, 4.6, 'air', False, 'ok', 'Belden'),
    ('Belden 8214', 50, 0.78, 1.6, 5.6, 'solid', False, 'ok', 'Belden 8214'),
    ('LMR-100', 50, 0.66, 7.41, 23.84, 'solid', True, 'ok', 'Times Microwave (LMR-100A)'),
    ('LMR-195', 50, 0.8, 3.75, 11.98, 'foam', True, 'ok', 'Times Microwave'),
    ('LMR-240', 50, 0.84, 2.52, 8.05, 'foam', False, 'ok', 'Times Microwave'),
    ('LMR-300', 50, 0.85, 2.0, 6.41, 'foam', False, 'ok', 'Times Microwave'),
    ('LMR-400', 50, 0.85, 1.28, 4.1, 'foam', False, 'ok', 'Times Microwave'),
    ('LMR-500', 50, 0.86, 1.01, 3.25, 'foam', False, 'ok', 'Times Microwave'),
    ('LMR-600', 50, 0.87, 0.8, 2.59, 'foam', False, 'ok', 'Times Microwave'),
    ('Heliax LDF4-50A (½")', 50, 0.88, 0.669, 2.16, 'foam', False, 'ok', 'CommScope / Andrew'),
    ('Heliax LDF5-50A (⅞")', 50, 0.89, 0.366, 1.18, 'foam', False, 'part', 'CommScope'),
    ('CNT-240', 50, 0.83, 2.8, 8.4, 'foam', False, 'part', 'CommScope'),
    ('CNT-400', 50, 0.85, 1.4, 4.2, 'foam', False, 'part', 'CommScope'),
    ('Ultraflex 7', 50, 0.83, 1.9, 5.8, 'foam', False, 'ok', 'Messi & Paoloni'),
    ('Ladder line 450 Ω', 450, 0.91, 0.25, 0.9, 'open', False, 'part', 'DX Engineering'),
    ('Open line 600 Ω', 600, 0.97, 0.15, 0.6, 'open', False, 'no', ''),
)]
BY_NAME = {c.name: c for c in CABLES}
DEFAULT = "LMR-400"


def total_loss(matched_db: float, swr: float) -> float:
    """Loss of the line with the extra loss of a mismatch at the antenna (ARRL Antenna Book)."""
    a = 10 ** (matched_db / 10)
    g = (swr - 1) / (swr + 1)
    return 10 * math.log10((a * a - g * g) / (a * (1 - g * g)))


def pick(name: str) -> Cable:
    return BY_NAME.get(name) or BY_NAME[DEFAULT]
