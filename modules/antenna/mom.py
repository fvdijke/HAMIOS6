"""Thin wires with the method of moments (mixed potentials, pulse currents), numpy only.

A structure is a list of wires (points, closed, radius). Wires may meet in one point: `joins` says which
wire ends feed the start of which other wire (radials that meet at the foot of a vertical).

Ground: `image` is the strength of the mirror image: 0 = free space, 1 = perfect ground, and for real soil
the reflection coefficient straight down. That is good enough for the impedance of an antenna above about
a tenth of a wavelength; the far field uses the angle-dependent coefficients (analysis.py).
"""

from __future__ import annotations

import numpy as np

ETA, C = 376.730, 299.792458
_GX, _GW = np.polynomial.legendre.leggauss(6)


class Mom:
    def __init__(self, wires, f: float, joins=(), step: float = .014, image: complex = 0):
        self.f, self.k, self.image = f, 2 * np.pi * f / C, image
        lam = C / f
        A, B, R, unk, span = [], [], [], [], []
        for pts, closed, a in wires:
            P = [np.array(q, float) for q in pts]
            if closed:
                P.append(P[0])
            N = [P[0]]
            for u, v in zip(P, P[1:]):
                n = max(2, int(np.ceil(np.linalg.norm(v - u) / (lam * step))))
                N += [u + (v - u) * i / n for i in range(1, n + 1)]
            n, i0 = len(N) - 1, len(A)
            A += N[:-1]
            B += N[1:]
            R += [a] * n
            span.append((i0, i0 + n - 1))
            unk += [(i0 + i - 1, i0 + i) for i in range(1, n)]
            if closed:
                unk.append((i0 + n - 1, i0))
            elif image and abs(N[0][2]) < 1e-9:
                unk.append((-1, i0))                              # stands on the ground plane
        unk += [(span[i][1], span[j][0]) for i, j in joins]
        self.A, self.B, self.r = np.array(A), np.array(B), np.array(R)
        self.unk = np.array(unk)

    def _psi(self, P, A, B, a):
        """(1/L) ∫ exp(-jkR)/(4πR) along each piece A-B, seen from the points P."""
        d = B - A
        L = np.linalg.norm(d, axis=1)
        u = d / L[:, None]
        r = P[:, None] - A[None]
        t = (r * u[None]).sum(2)
        rho2 = np.maximum((r ** 2).sum(2) - t ** 2, 0) + a[None] ** 2
        rho = np.sqrt(rho2)
        o = (np.arcsinh((L[None] - t) / rho) + np.arcsinh(t / rho)).astype(complex)
        for q, w in zip(.5 * (_GX + 1), .5 * _GW):
            R = np.sqrt((L[None] * q - t) ** 2 + rho2)
            o += w * L[None] * (np.exp(-1j * self.k * R) - 1) / R
        return o / (4 * np.pi * L[None])

    def solve(self, feed) -> complex:
        """Feed impedance; 1 volt at the node next to `feed`. Keeps the currents for the far field."""
        A, B, r = self.A, self.B, self.r
        p, q = self.unk[:, 0], self.unk[:, 1]
        n, M = len(self.unk), (A + B) / 2
        node = A[q]
        m0 = np.where((p < 0)[:, None], node, M[p])
        m1 = M[q]
        h0, h1, rr = node - m0, m1 - node, r[q]

        def blocks(sg):
            f = np.array((1., 1., sg))
            s = 1 if sg > 0 else -1
            Zv = 0
            for a, b, v in ((m0, node, h0), (node, m1, h1)):
                ok = np.linalg.norm(b - a, axis=1) > 1e-12
                P0, P1 = np.zeros((n, n), complex), np.zeros((n, n), complex)
                P0[:, ok] = self._psi((m0 + node) / 2, (a * f)[ok], (b * f)[ok], rr[ok])
                P1[:, ok] = self._psi((node + m1) / 2, (a * f)[ok], (b * f)[ok], rr[ok])
                w = v * f * s
                Zv = Zv + P0 * (h0 @ w.T) + P1 * (h1 @ w.T)
            return Zv, self._psi(M, A * f, B * f, r) * s

        Zv, Ph = blocks(1)
        if self.image:
            a, b = blocks(-1)
            Zv, Ph = Zv + a * self.image, Ph + b * self.image
        D = np.zeros((len(A), n))                                 # charge on the pieces
        j = np.arange(n)
        D[p[p >= 0], j[p >= 0]] += 1
        D[q, j] -= 1
        Z = 1j * self.k * ETA * Zv + ETA / (1j * self.k) * (D.T @ Ph @ D)
        dist = np.linalg.norm(node - np.array(feed, float), axis=1)
        at = np.where(dist < dist.min() + 1e-9)[0]
        if len(at) > 1:                                           # radials: every path through the foot of the mast
            at = at[q[at] == np.bincount(q[at]).argmax()]
        V = np.zeros(n, complex)
        V[at] = 1
        self.I = np.linalg.solve(Z, V)
        self.pos, self.dl = node, h0 + h1
        cur = self.I[at].sum()
        self.zin = 1 / cur
        self.pin = .5 * float(np.conj(cur).real)
        return self.zin

    def elements(self):
        """Current elements for the far field: position and I·dl (complex vector)."""
        return self.pos, self.I[:, None] * self.dl
