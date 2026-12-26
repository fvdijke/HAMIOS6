"""What an antenna does: feed impedance, SWR, gain and pattern over real ground, radial loss, noise, safety.

Gain is the field strength per watt that goes INTO the antenna, so what the ground swallows is counted
(a pattern scaled to its own total would come out 2-3 dB too high for a vertical).
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from . import designs as D
from .mom import C, ETA, Mom


def soil(f: float, name: str) -> complex:
    sig, er = D.SOILS[name]
    return er - 60j * C / f * sig


def _far(pos, idl, k, el, az, eps):
    """|field|² (as currents, two polarisations) in the directions el, az over soil eps (None: free space)."""
    el, az = np.broadcast_arrays(np.radians(np.asarray(el, float)), np.radians(np.asarray(az, float)))
    sh = el.shape
    ce, se, ca, sa = (g(q).ravel()[:, None] for g, q in ((np.cos, el), (np.sin, el), (np.cos, az), (np.sin, az)))
    x, y, z = pos.T
    ux, uy, uz = idl.T
    base = np.exp(1j * k * ce * (sa * x + ca * y))
    up, dn = base * np.exp(1j * k * se * z), base * np.exp(-1j * k * se * z)
    eh = ((ux * ca - uy * sa) * up).sum(1)
    ev = ((-ux * se * sa - uy * se * ca + uz * ce) * up).sum(1)
    if eps is not None:
        ih = ((-ux * ca + uy * sa) * dn).sum(1)
        iv = ((ux * se * sa + uy * se * ca + uz * ce) * dn).sum(1)
        c, q = ce[:, 0], se[:, 0]
        root = np.sqrt(eps - c * c)
        eh = eh - (q - root) / (q + root) * ih
        ev = ev + (eps * q - root) / (eps * q + root) * iv
    return (np.abs(eh) ** 2 + np.abs(ev) ** 2).reshape(sh)


def ground_loss(f: float, h: float, n: int, L: float, ground: str = "average", a: float = .00075) -> float:
    """Extra ohms at the foot of a vertical of h metres through the soil (Monteath), n radials of L metres."""
    sig, er = D.SOILS[ground]
    w = 2 * np.pi * f * 1e6
    k, mu = w / 299.792458e6, 4e-7 * np.pi
    eta = np.sqrt(1j * w * mu / (sig + 1j * w * er * 8.854e-12))
    r = np.geomspace(.05, 120 * np.pi / k, 12000)
    z = np.full(r.shape, eta)
    if n:
        q = 1j * w * mu * r / n * np.log(np.maximum(r / (n * a), 1.2))
        z = np.where(r < L, q * eta / (q + eta), eta)
    s = np.sin(k * h)
    s = math.copysign(max(abs(s), .2), s or 1)
    H = (np.exp(-1j * k * np.hypot(r, h)) - np.cos(k * h) * np.exp(-1j * k * r)) / s
    y = -z * H ** 2 / (2 * np.pi) / r
    return max(0., float((((y[1:] + y[:-1]) / 2 * np.diff(r)).sum()).real))


class Result:
    """The antenna as it hangs there: impedance, currents, gain."""

    def __init__(self, d: D.Design, ground: str, quick: bool = False):
        self.d, self.ground = d, ground
        self._cur = {}
        self.eps = soil(d.f, ground)
        self.k = 2 * np.pi * d.f / C
        self.r_ground = 0.
        if d.current is None:
            self.z, self.pos, self.idl, self.pin, self.mom = _solve(d, d.f, ground)
            if d.on_ground:
                n, L, _ = d.radials
                self.r_ground = ground_loss(d.f, d.wires[0].pts[1][2], n, L, ground)
                self.pin *= (self.z.real + self.r_ground) / self.z.real
                self.z += self.r_ground
        else:
            self.pos, self.idl = _given(d)
            self.z = complex(d.z_nominal or 50.)
            self.pin = None
            self.mom = None
        if d.z_nominal:
            self.z = complex(d.z_nominal)
        el, az = np.meshgrid(np.arange(1.5, 90, 3), np.arange(3, 360, 6), indexing="ij")
        if self.pin is None:                                     # receive only: directivity, not gain
            u = _far(self.pos, self.idl, self.k, el, az, self.eps)
            total = float((u * np.cos(np.radians(el))).sum()) * math.radians(3) * math.radians(6)
            self._c = 4 * math.pi / total
        else:
            self._c = 4 * math.pi * (self.k * ETA) ** 2 / (32 * math.pi ** 2 * ETA) / self.pin
        if quick:
            return
        e, a = np.meshgrid(np.arange(1, 91), np.arange(0, 360, 3), indexing="ij")
        g = self.dbi(e, a)
        i = np.unravel_index(int(g.argmax()), g.shape)
        if g[i] - g[:, 0].max() < .05:                             # symmetrical: name the main direction
            i = (int(g[:, 0].argmax()), 0)
        self.gain, self.el, self.az = float(g[i]), int(e[i]), int(a[i])

    def dbi(self, el, az):
        return 10 * np.log10(np.maximum(_far(self.pos, self.idl, self.k, el, az, self.eps), 1e-15) * self._c)

    def azimuth(self, el=None):
        return self.dbi(self.el if el is None else el, np.arange(361))

    def elevation(self, az=None):
        """0…180 degrees through the main direction: 0 is ahead, 180 behind."""
        a = self.az if az is None else az
        e = np.arange(181)
        return self.dbi(np.clip(np.where(e <= 90, e, 180 - e), .5, 90), np.where(e <= 90, a, a + 180))

    def front_back(self) -> float:
        g = self.azimuth()
        return float(g[self.az] - g[(self.az + 180) % 360])

    def current_at(self, wire: int, n: int = 60):
        """|I| along a wire (0…1 of the largest in the antenna) at n+1 points, for the drawing."""
        if (wire, n) not in self._cur:
            self._cur[wire, n] = self._along(wire, n)
        return self._cur[wire, n]

    def _along(self, wire: int, n: int):
        w = self.d.wires[wire]
        P = [np.array(q, float) for q in w.pts] + ([np.array(w.pts[0], float)] if w.closed else [])
        seg = [np.linalg.norm(b - a) for a, b in zip(P, P[1:])]
        cum = np.concatenate([[0], np.cumsum(seg)])
        u = np.linspace(0, cum[-1], n + 1)
        X = np.stack([np.interp(u, cum, [q[i] for q in P]) for i in range(3)], 1)
        if self.d.current is not None:
            return X, np.array([abs(self.d.current(v, cum[-1])) for v in u])
        dl = np.linalg.norm(self.idl, axis=1)
        I = np.abs(self.mom.I)
        out = np.zeros(n + 1)
        for i, q in enumerate(X):
            t = (X[min(i + 1, n)] - X[max(i - 1, 0)])
            t = t / (np.linalg.norm(t) or 1)
            dist = np.linalg.norm(self.pos - q, axis=1)
            along = np.abs((self.mom.dl / np.maximum(np.linalg.norm(self.mom.dl, axis=1), 1e-9)[:, None]) @ t)
            near = np.where(along > .6, dist, 1e9)
            j = np.argsort(near)[:2]
            wt = 1 / (near[j] + 1e-3 * dl.max() / max(dl.max(), 1e-12) + 1e-6)
            out[i] = (I[j] * wt).sum() / wt.sum()
        if not w.closed:
            for i, q in ((0, X[0]), (n, X[-1])):
                if np.linalg.norm(self.pos - q, axis=1).min() > 1e-6:
                    out[i] = 0
        return X, out / I.max()


def _image(d: D.Design, ground: str) -> complex:
    if d.on_ground:
        return 1.0
    n = np.sqrt(soil(d.f, ground))
    return complex((n - 1) / (n + 1))


def _solve(d: D.Design, f: float, ground: str):
    m = Mom([(w.pts, w.closed, w.r) for w in d.wires], f, d.joins, .02 if len(d.wires) > 1 or d.wires[0].closed else .014, _image(d, ground))
    z = m.solve(d.feed)
    pos, idl = m.elements()
    return z, pos, idl, m.pin, m


def _given(d: D.Design):
    pos, idl = [], []
    wires = [w for w in d.wires if w.role == "radiator"]
    for w in wires:
        P = [np.array(q, float) for q in w.pts] + ([np.array(w.pts[0], float)] if w.closed else [])
        L = sum(np.linalg.norm(b - a) for a, b in zip(P, P[1:]))
        u = 0.
        for a, b in zip(P, P[1:]):
            l = np.linalg.norm(b - a)
            n = max(2, int(math.ceil(l / (C / d.f) * 60)))
            for i in range(n):
                pos.append(a + (b - a) * (i + .5) / n)
                idl.append((b - a) / n * complex(d.current(u + l * (i + .5) / n, L)))
            u += l
    return np.array(pos), np.array(idl)


# ── tuning and matching ────────────────────────────────────────────────────────
def tune(kind, f, h, ground="average", **kw) -> D.Design:
    """The design with its tuned wire stretched until the antenna is resonant at this height."""
    d = D.make(kind, f, h, 1.0, **kw)
    if not d.tuned or d.current is not None:
        return d
    if d.match in ("unun49", "unun64"):                             # end-fed: where the high impedance is real
        ss = np.linspace(.90, 1.08, 10)
        zz = np.array([_solve(D.make(kind, f, h, float(s), **kw), f, ground)[0] for s in ss])
        fine = np.linspace(.90, 1.08, 181)
        y = [np.interp(fine, ss, q) for q in ((1 / zz).real, (1 / zz).imag)]
        zf, nom = 1 / (y[0] + 1j * y[1]), D.MATCH[d.match][0]
        best = None
        for r in (nom, 64, 49, 36, 25, 16):                        # turns 1:8 … 1:4; the usual one unless another is clearly better
            g = [swr(q / r) for q in zf]
            i = int(np.argmin(g))
            if best is None or g[i] < best[0] - .25:
                best = (g[i], float(fine[i]), r)
        d = D.make(kind, f, h, best[1], **kw)
        d.ratio = best[2] if best[2] != nom else 0
        return d
    s0, s1 = 1.0, 1.03
    x0, x1 = (_solve(D.make(kind, f, h, s, **kw), f, ground)[0].imag for s in (s0, s1))
    for _ in range(4):
        if abs(x1 - x0) < 1e-9:
            break
        s2 = min(1.15, max(.88, s1 - x1 * (s1 - s0) / (x1 - x0)))
        s0, x0, s1 = s1, x1, s2
        x1 = _solve(D.make(kind, f, h, s1, **kw), f, ground)[0].imag
        if abs(x1) < .2:
            break
    return D.make(kind, f, h, float(s1), **kw)


def swr(z, z0: float = 50.) -> float:
    g = abs((z - z0) / (z + z0))
    return float((1 + g) / (1 - g)) if g < .9999 else 999.


def after_match(match: str, z, f, f0: float, zc: complex, ratio: int = 0):
    """Impedance on the coax side at f; zc: the impedance at the design frequency f0."""
    ratio = ratio or D.MATCH[match][0]
    if ratio:
        return z / ratio
    if match == "qwave75":
        t = np.tan(np.pi / 2 * f / f0 * (1 - 1e-9))
        return 75 * (z + 75j * t) / (75 + 1j * z * t)
    if match == "hairpin":
        R = min(zc.real, 49.)
        xs, xp = -math.sqrt(R * (50 - R)) - zc.imag, 50 * math.sqrt(R / (50 - R))
        a, b = z + 1j * xs, 1j * xp * f / f0
        return a * b / (a + b)
    if match == "coil":
        return (z - 1j * zc.imag * f / f0) * 50 / zc.real if zc.imag < 0 else (z - 1j * zc.imag * f0 / f) * 50 / zc.real
    return z


def sweep(d: D.Design, ground: str, lo: float, hi: float, n: int = 61, points: int = 7):
    """f, Z at the feed point and SWR on the coax over a band. The wires stay as they are cut for d.f."""
    f = np.linspace(lo, hi, n)
    if d.z_nominal or d.current is not None:
        return f, np.full(n, complex(d.z_nominal or 50)), None
    ff = np.linspace(lo, hi, points)
    zz = np.array([_solve(d, float(q), ground)[0] for q in ff])
    if d.on_ground:
        zz = zz + ground_loss(d.f, d.wires[0].pts[1][2], d.radials[0], d.radials[1], ground)
    x = (f - lo) / (hi - lo) * 2 - 1
    c = np.polynomial.chebyshev.chebfit(np.linspace(-1, 1, points), np.stack([(1 / zz).real, (1 / zz).imag], 1), min(6, points - 1))
    y = np.polynomial.chebyshev.chebval(x, c)
    z = 1 / (y[0] + 1j * y[1])
    if d.match == "openline":
        return f, z, None
    zc = complex(np.interp(d.f, f, z.real), np.interp(d.f, f, z.imag))
    zi = after_match(d.match, z, f, d.f, zc, d.ratio)
    return f, z, np.array([swr(q) for q in zi])


@lru_cache(maxsize=256)
def analyse(kind: str, f: float, h: float, ground: str = "average", wire: str = "bare", radials: tuple | None = None,
            multiband: bool = False, side: float = 5.0, elements: int = 3) -> Result:
    kw = dict(wire=wire, radials=radials, multiband=multiband, side=side, elements=elements)
    return Result(tune(kind, f, h, ground, **kw), ground)


def over_height(kind: str, f: float, heights, ground="average", **kw):
    """Gain, elevation angle and impedance against height."""
    return [(h, r.gain, r.el, r.z) for h in heights for r in (analyse(kind, f, round(float(h), 2), ground, **kw),)]


# ── around it ──────────────────────────────────────────────────────────────────
NOISE = {"city": 76.8, "residential": 72.5, "rural": 67.2}


def noise_dbm(f: float, where: str = "residential", bw: float = 2400) -> float:
    """Man-made noise from outside in dBm (ITU-R P.372)."""
    return -174 + 10 * math.log10(bw) + NOISE[where] - 27.7 * math.log10(f)


DUTY = {"ssb": .2, "cw": .4, "digi": .5, "fm": 1.0}                # mean power as a part of the peak power


def e_limit(f: float) -> float:
    """V/m for the public, averaged over 30 minutes (ICNIRP 2020, table 5)."""
    return 300 / f ** .7 if f <= 30 else 27.7 if f <= 400 else 1.375 * math.sqrt(f)


CAREFUL = 28.0                                                    # V/m: stricter than e_limit on every band below 30 MHz


def safe_distance(mean_w: float, dbi, limit: float):
    """Metres to keep: d = √(30·P·G)/E."""
    return np.sqrt(30 * mean_w * 10 ** (np.asarray(dbi, float) / 10)) / limit


def peak_volts(watt: float, ohm: float) -> float:
    return math.sqrt(2 * watt * ohm)


def hop_km(el: float, layer: float = 300., R: float = 6371.) -> float:
    """Ground distance of one hop off a layer at that height."""
    e = math.radians(el)
    return 2 * R * (math.acos(R * math.cos(e) / (R + layer)) - e)


# Typical for middle latitudes with a fairly active sun, no forecast: critical frequency of the F2 layer in MHz.
FOF2 = {"day": 9.0, "night": 4.5}
SUN = {"day": 50.0, "night": None}                                # degrees from overhead
SPOTS = 100


def _slant(el, layer: float, R: float = 6371.):
    """1/cos of the angle at which a ray meets a layer at that height."""
    s = R * np.cos(np.radians(np.asarray(el, float))) / (R + layer)
    return 1 / np.sqrt(1 - s * s)


def max_freq(el, when: str):
    """Highest frequency (MHz) that the F2 layer at 300 km still sends back at this elevation angle."""
    return FOF2[when] * _slant(el, 300.)


def d_loss(f: float, el, when: str):
    """dB lost in the D layer in one hop (Lucas & Haydon): by day only, and most on the low bands."""
    if SUN[when] is None:
        return np.zeros(np.shape(el))
    act = (1 + .0037 * SPOTS) * math.cos(math.radians(.881 * SUN[when])) ** 1.3
    return 677.2 * act * _slant(el, 100.) / ((f + 1.2) ** 1.98 + 10.2)


def band_state(f: float, when: str) -> str:
    """open | fair | damped | closed, for the first hop over the F2 layer."""
    top = float(max_freq(3., when))
    if f > 1.12 * top:
        return "closed"
    if float(d_loss(f, 30., when)) > 12:
        return "damped"
    return "fair" if f > .85 * top else "open"
