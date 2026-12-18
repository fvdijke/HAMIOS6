"""
JT65 (JT65A) decoder and encoder.

Protocol (as WSJT-X): 72-bit message (jt_message) as 12 six-bit symbols,
Reed-Solomon (63,12) over GF(64) (field polynomial x^6+x+1, first root
alpha^3, 51 parity symbols), 7x9 interleaving, Gray code, 65-FSK: data on
tones 2..65, sync on tone 0 in 63 of the 126 symbols (pseudo-random
pattern). Symbols of 4096 samples at 11025 Hz (0.3715 s), tone spacing
11025/4096 = 2.69 Hz, start 1 s into the minute.

The decoder is a hard-decision errors-and-erasures RS decoder (Berlekamp-
Massey + Forney): it erases the least reliable symbols and retries. WSJT-X
uses a stronger soft-decision decoder, so it hears a little deeper.

Written from the protocol description; no WSJT-X code is used.
"""

from __future__ import annotations

import math

import numpy as np

from . import jt_message as M
from .ftx import Decode

RATE = 11025
NSPS = 4096
DF = RATE / NSPS
NSYM = 126
START = 1.0
NN, KK, NROOTS, FCR = 63, 12, 51, 3

_NPRC = (
    "10011000111111010100010110010001110011110110111100011010101100110101010010000001"
    "1000000011010010110101010011001001000011111111")
SYNC = np.array([int(c) for c in _NPRC], dtype=np.int8)
assert len(SYNC) == NSYM and SYNC.sum() == 63
SYNC_POS = np.flatnonzero(SYNC == 1)
DATA_POS = np.flatnonzero(SYNC == 0)

# ── GF(64) ──────────────────────────────────────────────────────────────────
_EXP = [0] * (2 * NN)
_LOG = [0] * 64
_x = 1
for _i in range(NN):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 64:
        _x ^= 0x43
for _i in range(NN, 2 * NN):
    _EXP[_i] = _EXP[_i - NN]


def _mul(a: int, b: int) -> int:
    return 0 if a == 0 or b == 0 else _EXP[_LOG[a] + _LOG[b]]


def _div(a: int, b: int) -> int:
    return 0 if a == 0 else _EXP[(_LOG[a] - _LOG[b]) % NN]


def _pow(e: int) -> int:
    return _EXP[e % NN]


# generator polynomial g(x) = prod (x - alpha^(FCR+i)), coefficients highest degree first
_GEN = [1]
for _i in range(NROOTS):
    r = _pow(FCR + _i)
    nxt = _GEN + [0]
    for _j in range(1, len(nxt)):
        nxt[_j] ^= _mul(_GEN[_j - 1], r)
    _GEN = nxt


def rs_encode(data: list[int]) -> list[int]:
    """12 symbols -> codeword (12 data + 51 parity), highest degree first (Karn layout)."""
    rem = list(data) + [0] * NROOTS
    for i in range(KK):
        c = rem[i]
        if c:
            for j in range(1, NROOTS + 1):
                rem[i + j] ^= _mul(_GEN[j], c)
    return list(data) + rem[KK:]


def rs_decode(cw: list[int], erasures: list[int] = ()) -> tuple[list[int], int] | None:
    """Errors-and-erasures decoding. cw[i] is the coefficient of x^(62-i).
    -> (corrected codeword, number of corrected symbols) or None."""
    # syndromes S_j = r(alpha^(FCR+j))
    synd = []
    for j in range(NROOTS):
        a, s = FCR + j, 0
        for i, c in enumerate(cw):
            if c:
                s ^= _mul(c, _pow(a * (NN - 1 - i)))
        synd.append(s)
    if not any(synd):
        return list(cw), 0
    # erasure locator Gamma(x) = prod (1 - X_k x), coefficients lowest degree first
    lam = [1]
    for e in erasures:
        xk = _pow(NN - 1 - e)
        lam = [(lam[i] if i < len(lam) else 0) ^ (_mul(xk, lam[i - 1]) if i >= 1 else 0)
               for i in range(len(lam) + 1)]
    nera = len(erasures)
    if nera > NROOTS:
        return None
    # Berlekamp-Massey, started from the erasure locator
    b = list(lam)
    L = nera
    for r in range(nera, NROOTS):
        d = 0
        for i in range(min(len(lam), r + 1)):
            d ^= _mul(lam[i], synd[r - i])
        b = [0] + b                                         # b(x) *= x
        if d:
            t = [(lam[i] if i < len(lam) else 0) ^ (_mul(d, b[i]) if i < len(b) else 0)
                 for i in range(max(len(lam), len(b)))]
            if 2 * L <= r + nera:
                L = r + 1 + nera - L
                b = [_div(c, d) for c in lam]
            lam = t
    while len(lam) > 1 and lam[-1] == 0:
        lam.pop()
    deg = len(lam) - 1
    if 2 * (deg - nera) + nera > NROOTS:
        return None
    # Chien search: roots X^-1 of lambda, X = alpha^(62-i)
    locs = []
    for i in range(NN):
        xinv = _pow(-(NN - 1 - i))
        v, p = 0, 1
        for c in lam:
            v ^= _mul(c, p)
            p = _mul(p, xinv)
        if v == 0:
            locs.append(i)
    if len(locs) != deg:
        return None
    # Forney: omega = S(x) * lambda(x) mod x^NROOTS
    omega = [0] * NROOTS
    for i, c in enumerate(lam):
        if c:
            for j in range(NROOTS - i):
                omega[i + j] ^= _mul(c, synd[j])
    out = list(cw)
    for i in locs:
        xinv = _pow(-(NN - 1 - i))
        num, p = 0, 1
        for c in omega:
            num ^= _mul(c, p)
            p = _mul(p, xinv)
        den, p = 0, 1                                       # lambda'(x): odd terms
        for k in range(1, len(lam), 2):
            den ^= _mul(lam[k], _pow(_LOG[xinv] * (k - 1)) if xinv else 0)
        if den == 0:
            return None
        err = _mul(_div(num, den), _pow((1 - FCR) * (NN - 1 - i)))     # X^(1-FCR) * omega / lambda'
        out[i] ^= err
    return out, len(locs)


# ── interleaving and Gray code ──────────────────────────────────────────────
_ILV = np.array([7 * (k % 9) + k // 9 for k in range(NN)])    # out[k] = in[_ILV[k]]


def _gray(n):
    return n ^ (n >> 1)


_INV_GRAY = np.zeros(64, dtype=np.int32)
for _v in range(64):
    _INV_GRAY[_gray(_v)] = _v


def encode(text: str) -> np.ndarray:
    """Message -> 126 tones 0..65."""
    dgen = M.pack(text)
    cw = rs_encode(list(reversed(dgen)))                      # Karn: data reversed, then parity
    sent = np.array(cw[::-1])                                 # sent = parity (reversed) + dgen
    inter = sent[_ILV]
    tones = np.zeros(NSYM, dtype=np.int32)
    tones[DATA_POS] = _gray(inter) + 2
    return tones


def synth(tones, freq: float, start: float = START, length: float = 60.0, amp: float = 1.0,
          rate: int = 12000) -> np.ndarray:
    """Continuous-phase 65-FSK; freq = sync tone."""
    out = np.zeros(int(length * rate))
    i0 = int(round(start * rate))
    n = min(int(NSYM * NSPS / RATE * rate), len(out) - i0)
    k = np.minimum((np.arange(n) * RATE / rate / NSPS).astype(int), NSYM - 1)
    f = freq + np.asarray(tones)[k] * DF
    out[i0:i0 + n] = amp * np.sin(2 * np.pi * np.cumsum(f) / rate)
    return out


def to_11025(x: np.ndarray, rate: int = 12000) -> np.ndarray:
    n_out = int(len(x) * RATE / rate)
    X = np.fft.rfft(x)
    return np.fft.irfft(X[:n_out // 2 + 1], n_out) * (n_out / len(x))


class Decoder:
    HOP = NSPS // 4
    NFFT = 2 * NSPS                          # half-tone bins
    F_LO, F_HI = 200.0, 2700.0               # sync tone range
    MAX_CAND = 30
    ERASE = (0, 10, 18, 26, 34, 40)
    SNR_CAL = -29.0

    def __init__(self):
        self._win = np.hanning(NSPS)

    def decode(self, audio12k) -> list[Decode]:
        x = to_11025(np.asarray(audio12k, dtype=np.float64))
        nfr = (len(x) - NSPS) // self.HOP + 1
        if nfr <= 4 * (NSYM - 1) + 1:
            return []
        b_lo = int(self.F_LO * self.NFFT / RATE)
        b_hi = int(self.F_HI * self.NFFT / RATE) + 2 * 66 + 2
        idx = np.arange(NSPS)[None, :] + self.HOP * np.arange(nfr)[:, None]
        p = np.empty((nfr, b_hi - b_lo), dtype=np.float32)
        for s in range(0, nfr, 64):
            p[s:s + 64] = np.abs(np.fft.rfft(x[idx[s:s + 64]] * self._win, self.NFFT, axis=1)[:, b_lo:b_hi]) ** 2
        p /= float(np.median(p)) or 1e-12
        nb = p.shape[1]
        nbt = nb - 2 * 66 - 1
        sync, data = 4 * SYNC_POS, 4 * DATA_POS
        max_s = min(nfr - 4 * (NSYM - 1) - 1, int(4.0 * RATE / self.HOP))
        cands = []
        for s in range(max_s):
            sc = p[s + sync, :nbt].mean(axis=0) - p[s + data, :nbt].mean(axis=0)
            for b in np.argsort(sc)[-8:]:
                cands.append((float(sc[b]), s, int(b)))
        cands.sort(reverse=True)
        picked = []
        for sc, s, b in cands:
            if sc < 0.9:
                break
            if any(abs(b - b2) <= 2 for _sc, _s, b2 in picked):
                continue
            picked.append((sc, s, b))
            if len(picked) >= self.MAX_CAND:
                break
        out, seen = [], set()
        for sc, s, b in picked:
            res = self._try(p, s, b, b_lo)
            if res is None:
                continue
            text, snr, dt, freq, s2, b2, tones, info = res
            self.last_info = info
            # take the decoded signal out, so its pieces do not look like other signals
            # (the window spreads a symbol over +-3 time steps and +-3 bins)
            rows = s2 + 4 * np.arange(NSYM)
            for d in range(-3, 4):
                for r0 in range(-3, 4):
                    rr = np.clip(rows + r0, 0, p.shape[0] - 1)
                    p[rr, np.clip(b2 + 2 * tones + d, 0, p.shape[1] - 1)] = 1.0
            if text in seen:
                continue
            seen.add(text)
            out.append(Decode("JT65", snr, dt, freq, text, sc))
        return out

    def _try(self, p, s, b, b_lo):
        for ds in (0, -1, 1):
            for db in (0, -1, 1):
                s2, b2 = s + ds, b + db
                if s2 < 0 or b2 < 0 or b2 + 2 * 66 >= p.shape[1] or s2 + 4 * (NSYM - 1) >= p.shape[0]:
                    continue
                x = p[s2 + 4 * DATA_POS][:, b2 + 2 * (2 + np.arange(64))]     # (63, 64)
                order = np.argsort(x, axis=1)
                hard = order[:, -1]
                top, second = x[np.arange(63), hard], x[np.arange(63), order[:, -2]]
                rel = (top - second) / (top + 1e-9)
                inter = _INV_GRAY[hard]
                sent = np.empty(NN, dtype=np.int32)
                sent[_ILV] = inter
                cw = sent[::-1].tolist()
                tx_to_cw = (NN - 1 - _ILV)                                  # tx symbol k -> cw index
                worst = np.argsort(rel)
                for ne in self.ERASE:
                    er = sorted(tx_to_cw[worst[:ne]].tolist())
                    got = rs_decode(cw, er)
                    if got is None:
                        continue
                    fixed, nfix = got
                    if len(set(fixed)) < 12:          # a constant word is a valid codeword: never a message
                        continue
                    nerr = sum(1 for i in range(NN) if fixed[i] != cw[i] and i not in er)
                    if 2 * nerr + ne > NROOTS - 4:                          # too close to the limit
                        continue
                    text = M.unpack(fixed[11::-1])
                    if text is None:
                        continue
                    tones = encode(text)
                    nhard = int(np.sum(tones[DATA_POS] - 2 != hard))
                    if nhard > 42:
                        continue
                    rows = s2 + 4 * np.arange(NSYM)
                    sig = float(np.mean(p[rows, b2 + 2 * tones]))
                    snr = 10 * math.log10(max(sig - 1.0, 1e-3)) + self.SNR_CAL
                    dt = s2 * self.HOP / RATE - START
                    freq = (b2 + b_lo) * RATE / self.NFFT
                    return (text, int(round(snr)), round(dt, 1), round(freq), s2, b2, tones,
                            (ne, nerr, nhard))
        return None


def decode(audio) -> list[Decode]:
    return Decoder().decode(audio)
