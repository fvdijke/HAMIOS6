"""The antennas: every type gives its wires in space, the lengths to cut, the radials or counterpoise and
the way it is fed. x runs along the wire, +y is the main direction, z is up; metres and MHz.

Lengths follow the published rules (468/f and so on); analysis.py then stretches the tuned wire until the
antenna is resonant at its own height, so nothing here depends on a rule of thumb being exact.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

C = 299.792458
FT = .3048

BANDS = {"160m": (1.81, 2.0), "80m": (3.5, 3.8), "60m": (5.3515, 5.3665), "40m": (7.0, 7.2), "30m": (10.1, 10.15),
         "20m": (14.0, 14.35), "17m": (18.068, 18.168), "15m": (21.0, 21.45), "12m": (24.89, 24.99),
         "CB": (26.965, 27.405), "10m": (28.0, 29.7), "6m": (50.0, 52.0), "2m": (144.0, 146.0), "70cm": (430.0, 440.0)}
BANDS_R2 = {"160m": (1.8, 2.0), "80m": (3.5, 4.0), "40m": (7.0, 7.3), "6m": (50.0, 54.0), "2m": (144.0, 148.0),
            "70cm": (420.0, 450.0)}

# insulation slows the wave along a wire: shorter than bare wire by this factor
WIRES = {"bare": 1.0, "pvc": .97, "pe": .98}
SOILS = {"poor": (.001, 5), "average": (.005, 13), "good": (.03, 20), "sea": (5., 81)}      # S/m, dielectric constant


# Yagis in wavelengths: half the length of reflector, driven element and directors, and their places on the boom.
# Worked out by tools/design_yagi.py for gain, a quiet back and a hairpin match; elements of radius YAGI_R.
YAGI_R = .0009
YAGI = {
    2: ((0.2467, 0.236),
        (-0.15, 0.0)),
    4: ((0.2525, 0.236, 0.2314, 0.2186),
        (-0.158, 0.0, 0.15, 0.392)),
    5: ((0.248, 0.236, 0.2326, 0.2269, 0.2187),
        (-0.164, 0.0, 0.114, 0.34, 0.636)),
    6: ((0.2495, 0.236, 0.2335, 0.2282, 0.2255, 0.2225),
        (-0.151, 0.0, 0.102, 0.313, 0.666, 0.949)),
    7: ((0.2484, 0.236, 0.2322, 0.2283, 0.2219, 0.223, 0.2189),
        (-0.138, 0.0, 0.074, 0.291, 0.636, 0.987, 1.282)),
    8: ((0.2487, 0.236, 0.2346, 0.2291, 0.2257, 0.2243, 0.2228, 0.2205),
        (-0.129, 0.0, 0.076, 0.287, 0.601, 0.944, 1.305, 1.621)),
    9: ((0.2474, 0.236, 0.2326, 0.2238, 0.2228, 0.2063, 0.2185, 0.2176, 0.2189),
        (-0.204, 0.0, 0.162, 0.434, 0.751, 1.033, 1.232, 1.586, 1.896)),
    10: ((0.2478, 0.236, 0.2313, 0.227, 0.2239, 0.197, 0.2197, 0.2168, 0.2192, 0.2192),
         (-0.174, 0.0, 0.136, 0.399, 0.728, 0.957, 1.123, 1.533, 1.905, 2.276)),
    11: ((0.2468, 0.236, 0.2316, 0.228, 0.2242, 0.2213, 0.2209, 0.2195, 0.221, 0.2214, 0.2168),
         (-0.193, 0.0, 0.139, 0.367, 0.636, 0.877, 1.16, 1.538, 1.909, 2.287, 2.607)),
    12: ((0.2474, 0.236, 0.2309, 0.2317, 0.224, 0.2245, 0.2191, 0.2157, 0.2183, 0.2153, 0.2171, 0.1999),
         (-0.151, 0.0, 0.089, 0.27, 0.58, 0.893, 1.271, 1.71, 2.086, 2.519, 2.819, 2.999)),
}


def yagi_max(band: str) -> int:
    """The most elements that still give a boom somebody can put up."""
    return {"40m": 4, "30m": 5, "20m": 6, "17m": 7, "15m": 8, "12m": 9, "CB": 10, "10m": 10}.get(band, 12)


def same_reactance(l: float, r: float, r0: float = YAGI_R) -> float:
    """Half length (wavelengths) of an element of radius r that behaves like l with radius r0: thick ones are shorter."""
    x = lambda q, a: 42.5 - 120 * (math.log(q / a) - 1) / math.tan(2 * math.pi * q)
    want, lo, hi = x(l, r0), .15, .32
    for _ in range(40):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if x(m, r) < want else (lo, m)
    return (lo + hi) / 2


def bands(region: int = 1) -> dict:
    return {b: (BANDS_R2.get(b, e) if region != 1 else e) for b, e in BANDS.items()}


@dataclass
class Wire:
    role: str                       # radiator | radial | counterpoise | reflector | director
    pts: list
    closed: bool = False
    r: float = .001


@dataclass
class Part:
    """One line of the cutting list."""
    key: str                        # ant.part.<key>
    n: int
    m: float
    role: str = "radiator"
    at: float | None = None         # its place on the boom, from the reflector


@dataclass
class Design:
    kind: str
    f: float
    h: float
    wires: list
    feed: tuple
    parts: list
    match: str                      # key in MATCH
    joins: list = field(default_factory=list)
    on_ground: bool = False         # stands on the ground with buried or lying radials
    radials: tuple | None = None    # (number, length m, "ground" | "elevated")
    masts: list = field(default_factory=list)          # (x, y, height)
    boom: tuple | None = None       # (from, to)
    rx: bool = False
    current: object = None          # receive antennas: current along the wire instead of a solution
    z_nominal: float | None = None  # not solved: this value is given by the way it is matched
    scale: float = 1.0
    tuned: bool = True
    ratio: int = 0                  # another transformer than MATCH says (thick end-fed elements)

    @property
    def transformer(self) -> int:
        return self.ratio or MATCH[self.match][0]

    def total_wire(self) -> float:
        return sum(p.n * p.m for p in self.parts)

    def size(self) -> tuple:
        """Width, depth and height of the box it needs."""
        P = [q for w in self.wires for q in w.pts]
        return tuple(max(q[i] for q in P) - min(q[i] for q in P) for i in (0, 1)) + (max(q[2] for q in P),)


@dataclass(frozen=True)
class Kind:
    key: str
    group: str                      # wire | vertical | beam | rx
    bands: tuple | None = None      # None: every band
    min_h: float = 2.0              # as a part of a wavelength it is checked in make()
    beam: bool = False


_UP40 = ("40m", "30m", "20m", "17m", "15m", "12m", "CB", "10m", "6m", "2m", "70cm")
_UP20 = _UP40[2:]
_HF = tuple(BANDS)[:12]
KINDS = [
    Kind("dipole", "wire"), Kind("inverted_v", "wire"), Kind("efhw", "wire"), Kind("ocf", "wire"), Kind("edz", "wire"),
    Kind("loop", "wire"), Kind("delta", "wire"),
    Kind("vertical", "vertical"), Kind("vertical58", "vertical", _UP40), Kind("vertical12", "vertical"), Kind("vertical1", "vertical", _UP20),
    Kind("jpole", "vertical", ("CB", "10m", "6m", "2m", "70cm")),
    Kind("yagi", "beam", _UP40, beam=True), Kind("moxon", "beam", _UP40, beam=True), Kind("quad", "beam", _UP40, beam=True),
    Kind("log", "rx", _HF), Kind("longwire", "rx", _HF), Kind("beverage", "rx", _HF), Kind("smallloop", "rx", _HF), Kind("miniwhip", "rx", _HF),
    Kind("discone", "rx", ("6m", "2m", "70cm")),
]
BY_KEY = {k.key: k for k in KINDS}

# how it is fed: impedance ratio of the transformer, choke needed, where the choke goes
#   choke: "in" = the current balun is the choke itself, "at" = at the feed point, "after" = some way down the coax
MATCH = {
    "balun11": (1, "in"), "direct": (1, "at"), "unun49": (49, "after"), "unun64": (64, "after"), "balun21": (2, "at"),
    "balun41": (4, "at"), "qwave75": (0, "at"), "hairpin": (0, "in"), "coil": (0, "at"), "openline": (0, "tuner"),
    "tap": (1, "at"), "unun9": (9, "house"), "trafo9": (9, "house"), "active": (1, "house"), "none": (1, "house"),
}


def min_height(kind: str, f: float) -> float:
    """Lowest height (m) that makes sense: loops and V's hang down from it."""
    lam = C / f
    return {"inverted_v": .25 * lam * .75 + .5, "delta": .30 * lam + 1, "quad": .13 * lam + 1.5,
            "log": 0, "vertical": 0, "vertical58": 0}.get(kind, min(2.0, max(.6, .05 * lam)))


def default_height(kind: str, f: float) -> float:
    lam = C / f
    h = {"vertical": 0. if f < 21 else 6., "vertical58": 0. if f < 21 else 8., "vertical12": .5 if f < 21 else 6.,
         "vertical1": .5 if f < 21 else 6., "jpole": 6., "log": 0., "longwire": 6., "beverage": 2., "smallloop": 1.8,
         "miniwhip": 6., "discone": 8.}.get(kind)
    if h is None:
        h = min(12., max(6., .5 * lam))
    return round(max(h, min_height(kind, f)), 1)


def make(kind: str, f: float, h: float, s: float = 1.0, wire: str = "bare", radials: tuple | None = None,
         multiband: bool = False, side: float = 5.0, elements: int = 3) -> Design:
    """s: stretch of the tuned wire (1 = the published rule); radials: (number, length) for a vertical on the ground."""
    lam, vf = C / f, WIRES.get(wire, 1.0)
    q = 234 / f * FT                                                # quarter wave of wire
    half = 2 * q * s
    real = lambda m: m * vf                                       # what you cut: insulation makes it shorter
    P = Part
    ra = .001
    if kind == "dipole":
        L = half / 2
        return Design(kind, f, h, [Wire("radiator", [(-L, 0, h), (0, 0, h), (L, 0, h)])], (0, 0, h),
                      [P("leg", 2, real(L))], "balun11", masts=[(-L - 1, 0, h), (L + 1, 0, h)], scale=s)
    if kind == "inverted_v":
        L, c = half / 2, math.cos(math.radians(45))
        d = min(L * c, h - .3)
        x = math.sqrt(max(L * L - d * d, 0))
        return Design(kind, f, h, [Wire("radiator", [(-x, 0, h - d), (0, 0, h), (x, 0, h - d)])], (0, 0, h),
                      [P("leg", 2, real(L))], "balun11", masts=[(0, 0, h)], scale=s)
    if kind in ("efhw", "ocf", "edz"):
        if kind == "efhw":
            cp = .05 * lam
            return Design(kind, f, h, [Wire("radiator", [(-half / 2, 0, max(h - cp, .2)), (-half / 2, 0, h), (half / 2, 0, h)])],
                          (-half / 2, 0, h), [P("radiator", 1, real(half)), P("counterpoise", 1, cp, "counterpoise")], "unun49",
                          radials=(1, cp, "counterpoise"), masts=[(-half / 2 - .6, 0, h), (half / 2 + .6, 0, h)], scale=s)
        if kind == "ocf":
            a, b = half / 3, half * 2 / 3
            return Design(kind, f, h, [Wire("radiator", [(-half / 2, 0, h), (-half / 2 + a, 0, h), (half / 2, 0, h)])],
                          (-half / 2 + a, 0, h), [P("leg_short", 1, real(a)), P("leg_long", 1, real(b))],
                          "balun41" if multiband else "balun21", masts=[(-half / 2 - .6, 0, h), (half / 2 + .6, 0, h)], scale=s)
        L = 600 / f * FT
        return Design(kind, f, h, [Wire("radiator", [(-L, 0, h), (0, 0, h), (L, 0, h)])], (0, 0, h), [P("leg", 2, real(L))],
                      "openline", masts=[(-L - 1, 0, h), (L + 1, 0, h)], tuned=False)
    if kind == "loop":
        a = 1005 / f * FT / 8 * s
        pts = [(0, -a, h), (a, -a, h), (a, a, h), (-a, a, h), (-a, -a, h)]
        return Design(kind, f, h, [Wire("radiator", pts, True)], (0, -a, h), [P("side", 4, real(2 * a))], "qwave75",
                      masts=[(x, y, h) for x in (-a, a) for y in (-a, a)], scale=s)
    if kind == "delta":
        a = 1005 / f * FT / 3 * s
        z = h - a * math.sqrt(3) / 2
        return Design(kind, f, h, [Wire("radiator", [(0, 0, z), (a / 2, 0, z), (0, 0, h), (-a / 2, 0, z)], True)], (0, 0, z),
                      [P("side", 3, real(a))], "qwave75", masts=[(0, 0, h)], scale=s)
    if kind in ("vertical", "vertical58"):
        L = q * s if kind == "vertical" else 585 / f * FT
        R = (246 / f * FT) if kind != "vertical" else q * 1.02
        m = "direct" if kind == "vertical" else "coil"
        ra = .001 if f < 21 else .008
        if h < .3:
            n, Lr = radials or (16, round(min(.125 * lam, 10), 1))
            return Design(kind, f, 0., [Wire("radiator", [(0, 0, 0), (0, 0, L)], r=ra)], (0, 0, 0),
                          [P("radiator", 1, real(L) if f < 21 else L), P("radial", n, Lr, "radial")], m, on_ground=True,
                          radials=(n, Lr, "ground"), scale=s, tuned=kind == "vertical")
        dz = min(R * math.sin(math.radians(45)), max(h - .3, 0)) if kind == "vertical" else 0.   # hanging radials: 50 ohm
        x = math.sqrt(R * R - dz * dz)
        W = [Wire("radial", [(x * math.cos(math.radians(45 + 90 * i)), x * math.sin(math.radians(45 + 90 * i)), h - dz), (0, 0, h)])
             for i in range(4)] + [Wire("radiator", [(0, 0, h), (0, 0, h + L)], r=ra)]
        return Design(kind, f, h, W, (0, 0, h), [P("radiator", 1, L), P("radial", 4, R, "radial")], m,
                      joins=[(i, 4) for i in range(4)], radials=(4, R, "elevated"), masts=[(0, 0, h)], scale=s,
                      tuned=kind == "vertical")
    if kind in ("vertical12", "vertical1", "jpole"):
        L = half if kind != "vertical1" else 4 * q * s
        cp, ra = .05 * lam, .001 if f < 21 else .008
        if kind == "jpole":
            st = q
            d = Design(kind, f, h, [Wire("radiator", [(0, 0, h + st), (0, 0, h + st + L)], r=.006)], (0, 0, h + st + L / 2),
                       [P("radiator", 1, L), P("stub", 1, st), P("tap", 1, .2 * st)], "tap", masts=[(0, 0, h)],
                       z_nominal=50., scale=s)
            return d
        return Design(kind, f, h, [Wire("radiator", [(cp, 0, h), (0, 0, h), (0, 0, h + L)], r=ra)], (0, 0, h),
                      [P("radiator", 1, real(L) if f < 21 else L), P("counterpoise", 1, cp, "counterpoise")],
                      "unun49" if kind == "vertical12" else "unun64", radials=(1, cp, "counterpoise"),
                      masts=[(0, 0, h)] if h > 1 else [], scale=s)
    if kind == "yagi":
        ra = .0125 if f < 45 else .005
        L, r_, d_ = half / 2, q * 1.05, q * .95
        a, b = .2 * lam, .15 * lam
        n = min(max(int(elements), 2), max(YAGI))
        if n != 3:
            half_, place = YAGI[n]
            l = [same_reactance(k, ra / lam) * lam for k in half_]
            y = [k * lam for k in place]
            W = [Wire("radiator", [(-L, 0, h), (0, 0, h), (L, 0, h)], r=ra)]
            W += [Wire("director" if i else "reflector", [(-l[i], y[i], h), (l[i], y[i], h)], r=ra) for i in range(n) if i != 1]
            parts = [P("reflector", 1, 2 * l[0], "reflector", 0.), P("driven", 1, 2 * L, at=-y[0])]
            parts += [P("director", 1, 2 * l[i], "director", y[i] - y[0]) for i in range(2, n)]
            m = (y[0] + y[-1]) / 2                                   # the mast: between two elements, near the balance point
            i = min(range(n - 1), key=lambda i: abs((y[i] + y[i + 1]) / 2 - m))
            return Design(kind, f, h, W, (0, 0, h), parts + [P("boom", 1, y[-1] - y[0], "boom")], "hairpin", masts=[(0, (y[i] + y[i + 1]) / 2, h)],
                          boom=((0, y[0], h), (0, y[-1], h)), scale=s)
        W = [Wire("radiator", [(-L, 0, h), (0, 0, h), (L, 0, h)], r=ra), Wire("reflector", [(-r_, -a, h), (r_, -a, h)], r=ra),
             Wire("director", [(-d_, b, h), (d_, b, h)], r=ra)]
        return Design(kind, f, h, W, (0, 0, h), [P("reflector", 1, 2 * r_, "reflector", 0.), P("driven", 1, 2 * L, at=a), P("director", 1, 2 * d_, "director", a + b),
                      P("boom", 1, a + b, "boom")], "hairpin", masts=[(0, 0, h)], boom=((0, -a, h), (0, b, h)), scale=s)
    if kind == "moxon":
        x = math.log10(.002 / lam)                                # Cebik (W4RNL), wire of 2 mm
        A = (-.0008571428571 * x * x - .009571428571 * x + .3398571429) * lam
        Bt = (-.002142857143 * x * x - .02035714286 * x + .008285714286) * lam
        G = (.001809523381 * x * x + .01780952381 * x + .05164285714) * lam
        T = (.001 * x + .07178571429) * lam
        y0, y1 = (Bt + G + T) / 2, -(Bt + G + T) / 2
        W = [Wire("radiator", [(-A / 2, y0 - Bt, h), (-A / 2, y0, h), (0, y0, h), (A / 2, y0, h), (A / 2, y0 - Bt, h)]),
             Wire("reflector", [(-A / 2, y1 + T, h), (-A / 2, y1, h), (A / 2, y1, h), (A / 2, y1 + T, h)])]
        return Design(kind, f, h, W, (0, y0, h), [P("width", 2, real(A)), P("tail_driven", 2, real(Bt)), P("tail_reflector", 2, real(T), "reflector"),
                      P("gap", 2, G, "gap")], "balun11", masts=[(0, 0, h)], boom=((0, y1, h), (0, y0, h)), tuned=False)
    if kind == "quad":
        base = 1005 / f * FT / 8
        a, b, sp = base * s, base * 1.05, .15 * lam
        sq = lambda k, y: [(0, y, h - k), (k, y, h - k), (k, y, h + k), (-k, y, h + k), (-k, y, h - k)]
        W = [Wire("radiator", sq(a, sp / 2), True), Wire("reflector", sq(b, -sp / 2), True)]
        return Design(kind, f, h, W, (0, sp / 2, h - a), [P("side", 4, real(2 * a)), P("side_reflector", 4, real(2 * b), "reflector"),
                      P("boom", 1, sp, "boom")], "qwave75", masts=[(0, 0, h)], boom=((0, -sp / 2, h), (0, sp / 2, h)), scale=s)
    # ── receive only: the pattern comes from the known current, there is nothing to match for transmitting ──
    k = 2 * math.pi / lam
    if kind == "log":
        a = side / 2
        pts = [(0, -a, .03), (a, -a, .03), (a, a, .03), (-a, a, .03), (-a, -a, .03)]
        return Design(kind, f, 0., [Wire("radiator", pts, True)], (0, -a, .03), [P("side", 4, side)], "trafo9", rx=True, tuned=False,
                      current=lambda u, L: math.cos(k / .8 * (u - L / 2)), z_nominal=450.)
    if kind == "longwire":
        L = min(max(q, 10), 50)
        cp = min(max(.2 * L, 2), 10)
        return Design(kind, f, h, [Wire("radiator", [(-L / 2, 0, h), (L / 2, 0, h)])], (-L / 2, 0, h),
                      [P("radiator", 1, L), P("counterpoise", 1, cp, "counterpoise")], "unun9", rx=True, tuned=False,
                      radials=(1, cp, "counterpoise"), masts=[(-L / 2 - .6, 0, h), (L / 2 + .6, 0, h)],
                      current=lambda u, L_: math.sin(k * (L_ - u)), z_nominal=450.)
    if kind == "beverage":
        L = min(max(lam, 60), 180)
        return Design(kind, f, h, [Wire("radiator", [(0, -L / 2, h), (0, L / 2, h)])], (0, -L / 2, h),
                      [P("radiator", 1, L), P("rod", 2, 1.2, "counterpoise")], "trafo9", rx=True, tuned=False,
                      radials=(2, 1.2, "rod"), current=lambda u, L_: complex(math.cos(k / .95 * u), -math.sin(k / .95 * u)), z_nominal=450.)
    if kind == "smallloop":
        a = .5
        pts = [(0, a * math.sin(2 * math.pi * i / 16), h - a * math.cos(2 * math.pi * i / 16)) for i in range(16)]
        return Design(kind, f, h, [Wire("radiator", pts, True, .01)], pts[0], [P("diameter", 1, 2 * a)], "active", rx=True, tuned=False,
                      masts=[(0, 0, h - a)], current=lambda u, L_: 1.0)
    if kind == "miniwhip":
        return Design(kind, f, h, [Wire("radiator", [(0, 0, h), (0, 0, h + .1)], r=.02)], (0, 0, h), [P("probe", 1, .1), P("height", 1, h, "mast")],
                      "active", rx=True, tuned=False, masts=[(0, 0, h)], current=lambda u, L_: 1.0)
    if kind == "discone":
        lo = {**BANDS}.get(next((b for b, e in BANDS.items() if e[0] <= f <= e[1]), ""), (f, f))[0]
        sl = .25 * C / lo
        ch, cr, dr = sl * math.cos(math.pi / 6), sl * math.sin(math.pi / 6), .35 * sl
        W = [Wire("radiator", [(0, 0, h + ch), (cr * math.cos(i * math.pi / 6), cr * math.sin(i * math.pi / 6), h)], r=.002) for i in range(12)]
        W += [Wire("director", [(0, 0, h + ch + .02), (dr * math.cos(i * math.pi / 6), dr * math.sin(i * math.pi / 6), h + ch + .02)], r=.002) for i in range(12)]
        return Design(kind, f, h, W, (0, 0, h + ch), [P("cone", 12, sl), P("disc", 1, 2 * dr, "director"), P("cone_base", 1, 2 * cr, "mast")],
                      "none", rx=True, tuned=False, masts=[(0, 0, h + ch)], z_nominal=50.,
                      current=lambda u, L_: math.cos(math.pi / 2 * min(u / L_, 1)))
    raise ValueError(kind)
