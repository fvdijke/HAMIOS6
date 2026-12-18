"""
72-bit messages of JT65 and JT9 (as WSJT-X): two 28-bit callsign fields and a
16-bit grid/report field, sent as 12 six-bit symbols.

Standard messages ("CQ K1ABC FN42", "PA0ABC K1ABC -15", "K1ABC PA0ABC RRR"),
"CQ nnn", QRZ, DE and 13-character free text. Compound callsigns with a
prefix or suffix (PJ4/K1ABC) are not decoded yet.

Written from the protocol description; no WSJT-X code is used.
"""

from __future__ import annotations

import math

NBASE = 37 * 36 * 10 * 27 * 27 * 27          # 262177560
NGBASE = 180 * 180
_CQ, _QRZ, _DE = NBASE + 1, NBASE + 2, 267796945
_TEXT = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ +-./?"
_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ "


def _nchar(c: str) -> int:
    if c.isdigit():
        return ord(c) - 48
    if "A" <= c <= "Z":
        return ord(c) - 55
    if c == " ":
        return 36
    return -1


# ── callsigns ───────────────────────────────────────────────────────────────
def pack_call(call: str) -> int | None:
    c = call.upper().strip()
    if c == "CQ":
        return _CQ
    if c == "QRZ":
        return _QRZ
    if c == "DE":
        return _DE
    if c.startswith("3DA0") and len(c) <= 7:
        c = "3D0" + c[4:]
    elif c.startswith("3X") and len(c) > 2 and c[2].isalpha():
        c = "Q" + c[2:]
    if len(c) > 6 or len(c) < 3:
        return None
    if c[2].isdigit():
        t = c.ljust(6)
    elif c[1].isdigit() and len(c) <= 5:
        t = (" " + c).ljust(6)
    else:
        return None
    n = [_nchar(x) for x in t]
    if min(n) < 0 or n[1] == 36 or n[2] > 9 or any(not (10 <= x <= 36) for x in n[3:]):
        return None
    v = 36 * n[0] + n[1]
    v = 10 * v + n[2]
    for x in n[3:]:
        v = 27 * v + x - 10
    return v


def unpack_call(n: int) -> str | None:
    if n < NBASE:
        c = [""] * 6
        for i in (5, 4, 3):
            c[i] = _CHARS[n % 27 + 10]
            n //= 27
        c[2] = _CHARS[n % 10]
        n //= 10
        c[1] = _CHARS[n % 36]
        n //= 36
        if n > 36:
            return None
        c[0] = _CHARS[n]
        s = "".join(c).strip()
        if s.startswith("3D0") and len(s) > 3:
            s = "3DA0" + s[3:]
        elif s.startswith("Q") and len(s) > 1 and s[1].isalpha():
            s = "3X" + s[1:]
        return s
    if n == _CQ:
        return "CQ"
    if n == _QRZ:
        return "QRZ"
    if n == _DE:
        return "DE"
    if NBASE + 3 <= n <= NBASE + 3 + 999:
        return f"CQ {n - NBASE - 3:03d}"
    return None                                  # prefix/suffix forms: not yet


# ── grid / report ───────────────────────────────────────────────────────────
def _grid2deg(g: str) -> tuple[float, float]:
    """Centre of a 4-character locator, WSJT convention (longitude positive WEST)."""
    g = g[:2].upper() + g[2:4] + "mm"
    nlong = 180 - 20 * (ord(g[0]) - 65)
    dlong = nlong - 2 * int(g[2]) - 5 * (ord(g[4]) - 97 + 0.5) / 60
    nlat = -90 + 10 * (ord(g[1]) - 65) + int(g[3])
    dlat = nlat + 2.5 * (ord(g[5]) - 97 + 0.5) / 60
    return dlong, dlat


def _deg2grid(dlong: float, dlat: float) -> str:
    if dlong < -180:
        dlong += 360
    if dlong > 180:
        dlong -= 360
    nlong = int(60 * (180 - dlong) / 5)
    n1 = nlong // 240
    n2 = (nlong - 240 * n1) // 24
    nlat = int(60 * (dlat + 90) / 2.5)
    m1 = nlat // 240
    m2 = (nlat - 240 * m1) // 24
    return f"{chr(65 + n1)}{chr(65 + m1)}{n2}{m2}"


def _is_grid(g: str) -> bool:
    return (len(g) == 4 and "A" <= g[0] <= "R" and "A" <= g[1] <= "R" and g[2:].isdigit())


def pack_grid(g: str) -> int | None:
    g = g.upper().strip()
    if g == "":
        return NGBASE + 1
    if g in ("RO", "RRR", "73"):
        return NGBASE + {"RO": 62, "RRR": 63, "73": 64}[g]
    r = g.startswith("R") and len(g) > 1 and g[1] in "+-"
    rep = g[1:] if r else g
    if len(rep) == 3 and rep[0] in "+-" and rep[1:].isdigit():
        n = int(rep)
        if -30 <= n <= -1:
            return NGBASE + (31 if r else 1) + (-n)
        return None                              # extended reports: not yet
    if _is_grid(g) and g[:2] != "KA" and g[:2] != "LA":
        dlong, dlat = _grid2deg(g)
        lon, lat = math.trunc(dlong), math.trunc(dlat + 90)
        return ((lon + 180) // 2) * 180 + lat
    return None


def unpack_grid(ng: int) -> str | None:
    if ng < NGBASE:
        dlat = ng % 180 - 90
        dlong = (ng // 180) * 2 - 180 + 2
        return _deg2grid(dlong, dlat)
    n = ng - NGBASE - 1
    if n == 0:
        return ""
    if 1 <= n <= 30:
        return f"-{n:02d}"
    if 31 <= n <= 60:
        return f"R-{n - 30:02d}"
    return {61: "RO", 62: "RRR", 63: "73"}.get(n)


# ── free text ───────────────────────────────────────────────────────────────
def _pack_text(msg: str) -> tuple[int, int, int] | None:
    s = msg.upper()[:13].ljust(13)
    if any(c not in _TEXT for c in s):
        return None
    nc1 = nc2 = nc3 = 0
    for c in s[:5]:
        nc1 = 42 * nc1 + _TEXT.index(c)
    for c in s[5:10]:
        nc2 = 42 * nc2 + _TEXT.index(c)
    for c in s[10:]:
        nc3 = 42 * nc3 + _TEXT.index(c)
    nc1 = 2 * nc1 + ((nc3 >> 15) & 1)
    nc2 = 2 * nc2 + ((nc3 >> 16) & 1)
    nc3 &= 32767
    return nc1, nc2, nc3 + 32768


def _unpack_text(nc1: int, nc2: int, ng: int) -> str:
    nc3 = ng & 32767
    if nc1 & 1:
        nc3 += 32768
    if nc2 & 1:
        nc3 += 65536
    nc1 >>= 1
    nc2 >>= 1
    out = []
    for v, k in ((nc1, 5), (nc2, 5), (nc3, 3)):
        part = []
        for _ in range(k):
            part.append(_TEXT[v % 42])
            v //= 42
        out.append("".join(reversed(part)))
    return "".join(out).rstrip()


# ── whole messages ──────────────────────────────────────────────────────────
def _to_symbols(nc1: int, nc2: int, ng: int) -> list[int]:
    v = (nc1 << 44) | (nc2 << 16) | ng
    return [(v >> (66 - 6 * i)) & 63 for i in range(12)]


def pack(text: str) -> list[int]:
    """Message -> 12 six-bit symbols (standard message, or free text)."""
    w = text.upper().split()
    if len(w) >= 2 and w[0] == "CQ" and len(w[1]) == 3 and w[1].isdigit():
        w = [f"CQ{w[1]}"] + w[2:]
    if 2 <= len(w) <= 3:
        a = w[0]
        nc1 = NBASE + 3 + int(a[2:]) if a.startswith("CQ") and a[2:].isdigit() else pack_call(a)
        nc2 = pack_call(w[1])
        ng = pack_grid(w[2] if len(w) == 3 else "")
        if None not in (nc1, nc2, ng):
            return _to_symbols(nc1, nc2, ng)
    t = _pack_text(text)
    if t is None:
        raise ValueError(f"cannot pack {text!r}")
    return _to_symbols(*t)


def unpack(sym) -> str | None:
    v = 0
    for x in sym:
        v = (v << 6) | int(x)
    nc1, nc2, ng = v >> 44, (v >> 16) & ((1 << 28) - 1), v & 0xFFFF
    if ng >= 32768:
        return _unpack_text(nc1, nc2, ng)
    c1, c2, g = unpack_call(nc1), unpack_call(nc2), unpack_grid(ng)
    if c1 is None or c2 is None or g is None or c2 in ("CQ", "QRZ", "DE") or c2.startswith("CQ "):
        return None
    return " ".join(x for x in (c1, c2, g) if x)
