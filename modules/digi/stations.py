"""
What a decoded FT8/FT4 message says about the station that sent it.

who(text, mycall) -> Heard(call, grid, kind, to)
  kind "cq": a CQ call; "me": the message is addressed to you; "" otherwise.
locate(call, grid) -> (lat, lon, country): the grid square when the message
  carries one, else the centre of the callsign's country (cty.dat).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

_GRID = re.compile(r"^[A-R]{2}[0-9]{2}$")


def _is_grid(w: str) -> bool:
    """A 4-character locator in a message. "RR73" looks like one (Arctic Ocean, near the
    date line) but in FT8/FT4 it always means "roger, 73": never a position (as WSJT-X)."""
    return bool(_GRID.match(w)) and w != "RR73"
_CALL = re.compile(r"^(?=.*\d)[A-Z0-9/]{3,11}$")


@dataclass
class Heard:
    call: str = ""          # sender ("" when unknown, e.g. free text)
    grid: str = ""
    kind: str = ""          # "cq", "me" or ""
    to: str = ""


def _clean(c: str) -> str:
    c = c.strip("<>")
    return "" if c == "..." else c


def _base(c: str) -> str:
    """PA0ABC/P -> PA0ABC; EA8/PA0ABC -> PA0ABC (the longest part with a digit)."""
    parts = [p for p in c.upper().split("/") if p]
    if not parts:
        return ""
    return max(parts, key=lambda p: (any(ch.isdigit() for ch in p), len(p)))


def is_call(c: str) -> bool:
    return bool(_CALL.match(c or "")) and any(ch.isalpha() for ch in c)


def who(text: str, mycall: str = "") -> Heard:
    w = text.upper().split()
    me = _base(mycall) if mycall else ""
    if not w:
        return Heard()
    if w[0].endswith(":") and len(w[0]) > 1:          # JS8Call: FROM: TO CMD ... / FROM: @HB HEARTBEAT GRID
        call = _clean(w[0][:-1])
        to = w[1] if len(w) > 1 else ""
        grid = w[-1] if len(w) > 2 and _is_grid(w[-1]) else ""
        if "CQ" in w[1:]:
            kind = "cq"
        else:
            kind = "me" if me and to and _base(_clean(to)) == me else ""
        return Heard(call if is_call(call) else "", grid, kind, to if not to.startswith("@") else "")
    if (len(w) == 3 and w[2].isdigit() and re.fullmatch(r"[A-R]{2}\d{2}([A-X]{2})?", w[1])
            and w[0] != "CQ"):                        # WSPR: CALL GRID dBm, <CALL> GRID6 dBm
        call = _clean(w[0])
        return Heard(call if is_call(call) else "", w[1], "", "")
    if ";" in text:                                   # DXpedition: A RR73; B <FOX> -08
        fox = _clean(w[-2]) if len(w) >= 4 else ""
        to = [_clean(w[0]), _clean(w[2])] if len(w) >= 3 else []
        kind = "me" if me and any(_base(x) == me for x in to if x) else ""
        return Heard(fox if is_call(fox) else "", "", kind, " ".join(to))
    if w[0] == "CQ":
        rest = w[1:]
        if len(rest) >= 2 and not is_call(_clean(rest[0])) and is_call(_clean(rest[1])):
            rest = rest[1:]                           # CQ DX / CQ EU / CQ 123
        call = _clean(rest[0]) if rest else ""
        grid = rest[1] if len(rest) > 1 and _is_grid(rest[1]) else ""
        return Heard(call if is_call(call) else "", grid, "cq", "")
    if w[0] in ("QRZ", "DE") and len(w) >= 2:
        call = _clean(w[1])
        grid = w[2] if len(w) > 2 and _is_grid(w[2]) else ""
        return Heard(call if is_call(call) else "", grid, "", "")
    if len(w) >= 2 and (is_call(_clean(w[0])) or w[0] == "<...>") and is_call(_clean(w[1])):
        to, call = _clean(w[0]), _clean(w[1])
        grid = w[2] if len(w) > 2 and _is_grid(w[2]) else ""
        kind = "me" if me and _base(to) == me else ""
        return Heard(call, grid, kind, to)
    return Heard()


def grid_center(grid: str) -> tuple[float, float] | None:
    g = grid.upper()
    if not _GRID.match(g[:4]):
        return None
    lon = (ord(g[0]) - 65) * 20 - 180 + int(g[2]) * 2 + 1.0
    lat = (ord(g[1]) - 65) * 10 - 90 + int(g[3]) + 0.5
    return lat, lon


def locate(call: str, grid: str = "") -> tuple[float, float, str] | None:
    """(lat, lon, country name) or None."""
    country, pos = "", None
    try:
        from modules.cty import lookup
        ent = lookup(_base(call)) if call else None
    except Exception:
        ent = None
    if ent is not None:
        country, pos = ent.name, (ent.lat, ent.lon)
    if grid:
        gp = grid_center(grid)
        if gp is not None:
            pos = gp
    if pos is None:
        return None
    return pos[0], pos[1], country


def distance_bearing(lat1, lon1, lat2, lon2) -> tuple[float, float]:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    km = 2 * 6371.0 * math.asin(min(1.0, math.sqrt(a)))
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return km, (math.degrees(math.atan2(y, x)) + 360) % 360
