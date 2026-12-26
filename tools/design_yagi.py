#!/usr/bin/env python3
"""Works out the yagis of the Antenna Designer (modules/antenna/designs.py, YAGI).

    design_yagi.py check            the solver against the measured yagis of NBS Technical Note 688
    design_yagi.py N [seconds]      best lengths and places for N elements

All in wavelengths, in free space, elements of radius RA. The score asks for gain and a quiet back over a band
of 2 percent and for at least 25 ohm at the feed point, so that a hairpin can match it.
"""
import math
import os
import sys
import time

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np

from modules.antenna.analysis import _far
from modules.antenna.mom import C, ETA, Mom

RA = .0009
BOOM = {2: .15, 3: .35, 4: .55, 5: .80, 6: 1.10, 7: 1.42, 8: 1.75, 9: 2.10, 10: 2.45, 11: 2.80, 12: 3.15}
REAR = np.arange(100, 181, 5.)


def look(half, y, ra=RA, f=1., step=.03):
    """(gain dBi, rear dB below it, feed impedance); half lengths and places of reflector, driven, directors …"""
    F = C * f                                                       # a wavelength of 1 m at f = 1
    m = Mom([([(-half[1], y[1], 0), (0, y[1], 0), (half[1], y[1], 0)], False, ra)]
            + [([(-l, q, 0), (l, q, 0)], False, ra) for i, (l, q) in enumerate(zip(half, y)) if i != 1], F, step=step)
    z = m.solve((0, y[1], 0))
    pos, idl = m.elements()
    k = 2 * math.pi * f
    c = 4 * math.pi * (k * ETA) ** 2 / (32 * math.pi ** 2 * ETA) / m.pin
    g = 10 * np.log10(np.maximum(_far(pos, idl, k, np.concatenate([[0], 0 * REAR, 180 - REAR]), np.concatenate([[0], REAR, 0 * REAR + 180]), None), 1e-12) * c)
    return g[0], g[0] - g[1:].max(), z


_X, _W = np.polynomial.legendre.leggauss(24)


def quick(half, y, f, ra=RA):
    """The same as look(), with a sinusoidal current on every element (induced EMF): some hundred times faster."""
    k, l, y = 2 * math.pi * f, np.asarray(half), np.asarray(y)
    x, w = (_X + 1) / 2, _W                                          # half an element; the other half is the same
    X = l[:, None] * x                                              # [m, q]
    d = np.abs(y[:, None] - y[None]) + ra * np.eye(len(l))
    F = 0
    for off, c in ((-1, 1.), (1, 1.), (0, -2 * np.cos(k * l))):
        R = np.sqrt((X[:, None, :] + off * l[None, :, None]) ** 2 + d[..., None] ** 2)
        F = F + (c if np.isscalar(c) else c[None, :, None]) * np.exp(-1j * k * R) / R
    Z = 30j * (np.sin(k * (l[:, None] - X))[:, None, :] * F * (w * l[:, None])[:, None, :]).sum(-1)
    s1 = math.sin(k * l[1])
    V = np.zeros(len(l), complex)
    V[1] = s1
    I = np.linalg.solve(Z, V)
    z = 1 / (I[1] * s1)
    pin = .5 * (I[1] * s1).real
    c = 1 - np.cos(k * l)
    H = np.exp(1j * k * np.cos(np.radians(np.concatenate([[0], REAR])))[:, None] * y) @ (I * c)
    q = np.radians(REAR[:-1])
    E = (np.exp(1j * k * np.cos(q)[:, None] * y) * (np.cos(k * np.sin(q)[:, None] * l) - np.cos(k * l)) / np.cos(q)[:, None]) @ I
    g = 10 * np.log10(60 * np.abs(np.concatenate([H, E])) ** 2 / pin + 1e-12)
    return g[0], g[0] - g[1:].max(), z


def score(half, y, how=quick):
    s, x = 0, []
    for f, w in ((.987, .25), (1., .5), (1.013, .25)):
        g, fb, z = how(half, y, f=f)
        want = 11 if len(y) == 2 else 20
        s += w * (g - .11 * max(0, want - fb) - .10 * max(0, 27 - z.real) - .03 * max(0, z.real - 45))
        x.append(z.imag)
    return s - .02 * max(0, abs(x[2] - x[0]) - 22)                   # and an SWR that stays low over the band


def split(x, n):
    g = np.maximum(x[n - 1:], .07)
    y = np.concatenate([[0], np.cumsum(g / g.sum() * BOOM[n])])
    return np.concatenate([[x[0]], [.236], x[1:n - 1]]), y - y[1]


def climb(x, n, seconds, rng, how=quick, k=1.):
    """Step, keep what is better, remember the direction."""
    sig = np.concatenate([[.004], np.full(n - 2, .004), np.full(n - 1, .03 if n > 2 else 0)])
    t0, best, runs = time.time(), score(*split(x, n), how), 0
    cov = np.zeros((len(x), len(x)))
    while time.time() - t0 < seconds:
        d = sig * rng.normal(size=len(x)) * k * (rng.random(len(x)) < .5)
        if rng.random() < .5 and cov.any():
            d = np.linalg.cholesky(cov + 1e-12 * np.eye(len(x))) @ rng.normal(size=len(x)) * 2 * k ** .5
        s = score(*split(x + d, n), how)
        runs += 1
        if s > best:
            x, best, k = x + d, s, min(k * 1.4, 2)
            cov = .9 * cov + .1 * np.outer(d, d)
        else:
            k = max(k * .985, .01)
    return x, best, runs


def design(n, seconds):
    rng = np.random.default_rng(n)
    tries, runs = [], 0
    for i in range(6):
        gaps = np.array([.16, .10] + [.25] * (n - 3) if n > 2 else [BOOM[n]]) * rng.uniform(.7, 1.3, n - 1)
        x = np.concatenate([[.247], .226 - .0025 * np.arange(n - 2) + rng.normal(0, .003, n - 2), gaps * BOOM[n] / gaps.sum()])
        q = climb(x, n, seconds / 10, rng)
        tries.append((q[1], i, q[0]))
        runs += q[2]
    x = max(tries)[2]
    x, _s, r = climb(x, n, seconds / 5, rng, k=.2)
    a, b = quick(*split(x, n), 1.), look(*split(x, n))
    print(f"{n}: quick {a[0]:.2f} dBi {a[1]:.1f} dB, exact {b[0]:.2f} dBi {b[1]:.1f} dB")
    x, best, r2 = climb(x, n, seconds / 5, rng, look, .1)            # the last bit with the real solver
    return *split(x, n), best, runs + r + r2


if __name__ == "__main__":
    if sys.argv[1] == "check":
        r = .00425
        for name, L, dbd in (("0.4", [.482, .466, .442], 7.1), ("0.8", [.482, .466, .428, .424, .428], 9.2),
                             ("1.2", [.482, .466, .428, .420, .420, .428], 10.2)):
            sp = .25 if name == "1.2" else .2
            y = np.concatenate([[-.2, 0], np.arange(1, len(L) - 1) * sp])
            g, fb, z = look(np.array(L) / 2, y, r, step=.02)
            print(f"NBS {name} λ: {g - 2.15:.1f} dBd (measured {dbd}), rear {fb:.0f} dB, {z:.0f}")
    else:
        n = int(sys.argv[1])
        half, y, s, runs = design(n, float(sys.argv[2]) if len(sys.argv) > 2 else 40)
        if n > 4:                                                   # above its frequency a long yagi falls off fast: a little margin
            half = np.where(np.arange(n) == 1, half, half * .996)
        print(f"    {n}: ({tuple(round(float(q), 4) for q in half)}, {tuple(round(float(q), 3) for q in y)}),")
        for f in (.985, .99, 1, 1.01, 1.015):
            g, fb, z = look(half, y, f=f, step=.02)
            print(f"       {f}: {g:.2f} dBi  {fb:.1f} dB  {z:.0f}")
        print(f"       {runs} runs")
