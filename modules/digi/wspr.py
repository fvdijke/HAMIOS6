"""
WSPR (WSPR-2) decoder and encoder, numpy + a sequential (Fano) decoder.

Protocol (as WSJT-X): 50-bit message (28-bit callsign, 15-bit locator, 7-bit
power) + 31 zero tail bits, convolutional code K=32 rate 1/2 (Layland-
Lushbaugh polynomials 0xF2D05351 / 0xE4613C47), 162 channel bits interleaved
by 8-bit bit reversal, symbol = sync bit + 2 x data bit, 4-FSK with tone
spacing 12000/8192 Hz and 8192 samples per symbol at 12 kHz (110.6 s),
starting 1 s after the even minute.

Messages: type 1 "K1ABC FN42 37" and type 3 "<K1ABC> FN42AX 37" (hashed
callsign, 6-character locator; the call is filled in when it was heard in a
type-1 message). Type 2 (compound callsigns) is not decoded yet.

Written from the protocol description; no WSJT-X code is used.
"""

from __future__ import annotations

import math

import numpy as np

from .ftx import Decode

SAMPLE_RATE = 12000
NSPS = 8192                                 # samples per symbol
DF = SAMPLE_RATE / NSPS                     # tone spacing 1.4648 Hz
NSYM = 162
START = 1.0                                 # nominal start after the even minute (s)
POLY1, POLY2 = 0xF2D05351, 0xE4613C47
NBITS = 81                                  # 50 message bits + 31 tail bits

SYNC = np.array([int(c) for c in (
    "110000001000111000100101111000000010010100000010110011010001101000011010101010010010110001101010001000001001001110110011010001110000010100110000000110101100011000")],
    dtype=np.int8)
assert len(SYNC) == NSYM


def _bitrev8(i: int) -> int:
    return int(f"{i:08b}"[::-1], 2)


# interleave: channel bit p goes to position PERM[p]
PERM = np.array([j for j in (_bitrev8(i) for i in range(256)) if j < NSYM], dtype=np.int32)


# ── message packing ─────────────────────────────────────────────────────────
def _cc(ch: str) -> int:
    if ch.isdigit():
        return ord(ch) - 48
    if ch == " ":
        return 36
    if "A" <= ch <= "Z":
        return ord(ch) - 55
    return -1


def pack_call(call: str) -> int | None:
    call = call.upper().strip()
    if not 3 <= len(call) <= 6:
        return None
    if len(call) > 2 and call[2].isdigit():
        c6 = call.ljust(6)
    elif call[1].isdigit():
        c6 = (" " + call).ljust(6)
    else:
        return None
    if len(c6) != 6:
        return None
    c = [_cc(x) for x in c6]
    if min(c) < 0 or c[2] > 9 or any(not (10 <= x <= 36) for x in c[3:]) or c[1] > 35 or c[0] == 36 and False:
        return None
    n = c[0]
    n = n * 36 + c[1]
    n = n * 10 + c[2]
    for x in c[3:]:
        n = n * 27 + (x - 10)
    return n


_CALL_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ "


def unpack_call(n: int) -> str | None:
    if n >= 262177560:
        return None
    c = [0] * 6
    for i in (5, 4, 3):
        c[i] = _CALL_CHARS[n % 27 + 10]
        n //= 27
    c[2] = _CALL_CHARS[n % 10]
    n //= 10
    c[1] = _CALL_CHARS[n % 36]
    n //= 36
    if n > 36:
        return None
    c[0] = _CALL_CHARS[n]
    return "".join(c).strip()


def pack_grid_power(grid: str, power: int) -> int:
    g = grid.upper()
    g0, g1, g2, g3 = ord(g[0]) - 65, ord(g[1]) - 65, int(g[2]), int(g[3])
    m = (179 - 10 * g0 - g2) * 180 + 10 * g1 + g3
    return m * 128 + power + 64


def _grid_of(m: int) -> str | None:
    if m > 32400:                                 # 180 x 180
        return None
    a, b = divmod(m, 180)                         # a = 179 - 10*g0 - g2, b = 10*g1 + g3
    a = 179 - a
    g0, g2 = divmod(a, 10)
    g1, g3 = divmod(b, 10)
    if not (0 <= g0 < 18 and 0 <= g1 < 18):
        return None
    return f"{chr(65 + g0)}{chr(65 + g1)}{g2}{g3}"


_POWERS = {0, 3, 7}                               # last digit of a valid power (dBm)


def nhash(key: bytes, initval: int = 146) -> int:
    """Bob Jenkins' lookup3 hashlittle, 15 bits (as WSJT-X's nhash)."""
    M = 0xFFFFFFFF

    def rot(x, k):
        return ((x << k) | (x >> (32 - k))) & M

    length = len(key)
    a = b = c = (0xDEADBEEF + length + initval) & M
    k = key
    while len(k) > 12:
        a = (a + int.from_bytes(k[0:4], "little")) & M
        b = (b + int.from_bytes(k[4:8], "little")) & M
        c = (c + int.from_bytes(k[8:12], "little")) & M
        a = (a - c) & M; a ^= rot(c, 4); c = (c + b) & M
        b = (b - a) & M; b ^= rot(a, 6); a = (a + c) & M
        c = (c - b) & M; c ^= rot(b, 8); b = (b + a) & M
        a = (a - c) & M; a ^= rot(c, 16); c = (c + b) & M
        b = (b - a) & M; b ^= rot(a, 19); a = (a + c) & M
        c = (c - b) & M; c ^= rot(b, 4); b = (b + a) & M
        k = k[12:]
    if not k:
        return c & 32767
    k = k + bytes(12 - len(k))
    a = (a + int.from_bytes(k[0:4], "little")) & M
    b = (b + int.from_bytes(k[4:8], "little")) & M
    c = (c + int.from_bytes(k[8:12], "little")) & M
    c ^= b; c = (c - rot(b, 14)) & M
    a ^= c; a = (a - rot(c, 11)) & M
    b ^= a; b = (b - rot(a, 25)) & M
    c ^= b; c = (c - rot(b, 16)) & M
    a ^= c; a = (a - rot(c, 4)) & M
    b ^= a; b = (b - rot(a, 14)) & M
    c ^= b; c = (c - rot(b, 24)) & M
    return c & 32767


class Hashes:
    """Callsigns heard in type-1 messages, for the hashed calls of type 3."""

    def __init__(self):
        self._by: dict[int, str] = {}

    def save(self, call: str):
        self._by[nhash(call.encode())] = call

    def get(self, h: int) -> str | None:
        return self._by.get(h)


def unpack(bits50: int, hashes: Hashes | None = None) -> str | None:
    n1 = bits50 >> 22
    n2 = bits50 & ((1 << 22) - 1)
    ntype = (n2 & 127) - 64
    if ntype >= 0 and ntype <= 60 and ntype % 10 in _POWERS:          # type 1
        call, grid = unpack_call(n1), _grid_of(n2 >> 7)
        if not call or not grid:
            return None
        if hashes is not None:
            hashes.save(call)
        return f"{call} {grid} {ntype}"
    if ntype < 0:                                                      # type 3
        power = -(ntype + 1)
        if not (0 <= power <= 60 and power % 10 in _POWERS):
            return None
        g6 = unpack_call(n1)
        if not g6 or len(g6) != 6:
            return None
        grid = g6[5] + g6[:5]
        if not ("A" <= grid[0] <= "R" and "A" <= grid[1] <= "R" and grid[2:4].isdigit()
                and "A" <= grid[4] <= "X" and "A" <= grid[5] <= "X"):
            return None
        call = hashes.get((n2 - ntype - 64) // 128) if hashes is not None else None
        return f"<{call or '...'}> {grid} {power}"
    return None                                                        # type 2: not yet


def pack(text: str) -> int:
    """'K1ABC FN42 37' -> 50 bits (type 1 only; for tests)."""
    call, grid, power = text.split()
    n = pack_call(call)
    if n is None:
        raise ValueError(f"callsign {call!r} cannot be packed")
    return (n << 22) | pack_grid_power(grid, int(power))


# ── convolutional code ──────────────────────────────────────────────────────
def _parity(x: int) -> int:
    return x.bit_count() & 1


def conv_encode(bits50: int) -> np.ndarray:
    """50 bits -> 162 channel bits (before interleaving)."""
    out = []
    state = 0
    for i in range(NBITS):
        b = (bits50 >> (49 - i)) & 1 if i < 50 else 0
        state = ((state << 1) | b) & 0xFFFFFFFF
        out.append(_parity(state & POLY1))
        out.append(_parity(state & POLY2))
    return np.array(out[:NSYM], dtype=np.int8)


def encode(text: str) -> np.ndarray:
    """Message -> 162 channel symbols 0..3."""
    cb = conv_encode(pack(text))
    inter = np.zeros(NSYM, dtype=np.int8)
    inter[PERM] = cb
    return SYNC + 2 * inter


def synth(symbols, freq: float, start: float = START, length: float = 120.0, amp: float = 1.0) -> np.ndarray:
    """Continuous-phase 4-FSK at 12 kHz; freq = centre of the four tones."""
    out = np.zeros(int(length * SAMPLE_RATE))
    f = np.repeat(freq + (np.asarray(symbols) - 1.5) * DF, NSPS)
    phase = 2 * np.pi * np.cumsum(f) / SAMPLE_RATE
    i0 = int(round(start * SAMPLE_RATE))
    n = min(len(f), len(out) - i0)
    out[i0:i0 + n] = amp * np.sin(phase[:n])
    return out


def fano(llr: np.ndarray, delta: float = 2.0, max_cycles: int = 80_000,
         nmsg: int = 50, ntail: int = 31) -> int | None:
    """Sequential decoding of the K=32 r=1/2 code: soft channel bits (LLR, >0 = 1)
    -> nmsg message bits, or None. WSPR: 50 + 31 tail bits; JT9: 72 + 31."""
    # branch metrics per channel bit: log2(P(b|r)/0.5) - 1/2 (rate 1/2 bias)
    l = np.clip(llr, -30, 30)
    m1 = (1.0 - np.log2(1.0 + np.exp(-l)) - 0.5).tolist()
    m0 = (1.0 - np.log2(1.0 + np.exp(l)) - 0.5).tolist()
    n = nmsg + ntail
    nsym = len(m1)

    def branch(i, state):
        """Metrics of bit 0 and bit 1 at node i (state = bits before it)."""
        res = []
        for b in (0, 1):
            s = ((state << 1) | b) & 0xFFFFFFFF
            p1, p2 = _parity(s & POLY1), _parity(s & POLY2)
            k = 2 * i
            m = (m1[k] if p1 else m0[k]) if k < nsym else 0.0
            m += (m1[k + 1] if p2 else m0[k + 1]) if k + 1 < nsym else 0.0
            res.append(m)
        return res

    gamma = [0.0] * (n + 1)
    state = [0] * (n + 1)
    tm = [None] * (n + 1)                 # [(metric, bit), (metric, bit)] best first
    idx = [0] * (n + 1)
    bits = [0] * n

    def setup(i):
        a, b = branch(i, state[i])
        if i >= nmsg:                      # tail: only bit 0
            tm[i] = [(a, 0), (-1e9, 1)]
        else:
            tm[i] = [(a, 0), (b, 1)] if a >= b else [(b, 1), (a, 0)]
        idx[i] = 0

    t = 0.0
    i = 0
    setup(0)
    for _ in range(max_cycles):
        ng = gamma[i] + tm[i][idx[i]][0]
        if ng >= t:
            if gamma[i] < t + delta:        # first visit: tighten the threshold
                while ng >= t + delta:
                    t += delta
            bit = tm[i][idx[i]][1]
            bits[i] = bit
            state[i + 1] = ((state[i] << 1) | bit) & 0xFFFFFFFF
            gamma[i + 1] = ng
            i += 1
            if i == n:
                v = 0
                for j in range(nmsg):
                    v = (v << 1) | bits[j]
                return v
            setup(i)
            continue
        while True:                         # look back
            if i == 0 or gamma[i - 1] < t:
                t -= delta
                idx[i] = 0
                break
            i -= 1
            if i < nmsg and idx[i] == 0:
                idx[i] = 1
                break
    return None


# ── decoder ─────────────────────────────────────────────────────────────────
class Decoder:
    HOP = NSPS // 4                         # quarter-symbol time steps
    NFFT = 2 * NSPS                         # half-tone frequency steps
    F_LO, F_HI = 1300.0, 1700.0             # audio band searched (WSPR sub-band 1400-1600 Hz)
    MAX_CAND = 40
    SNR_CAL = -32.0                         # set by simulation: report SNR in 2500 Hz

    def __init__(self):
        self.hashes = Hashes()
        self._win = np.hanning(NSPS)

    def _spectra(self, audio: np.ndarray):
        nfr = (len(audio) - NSPS) // self.HOP + 1
        if nfr <= 4 * NSYM:
            return None, 0
        b_lo = int(self.F_LO * self.NFFT / SAMPLE_RATE)
        b_hi = int(self.F_HI * self.NFFT / SAMPLE_RATE)
        idx = np.arange(NSPS)[None, :] + self.HOP * np.arange(nfr)[:, None]
        p = np.empty((nfr, b_hi - b_lo), dtype=np.float32)
        for s in range(0, nfr, 64):                         # in blocks: keeps memory small
            fr = audio[idx[s:s + 64]] * self._win
            p[s:s + 64] = np.abs(np.fft.rfft(fr, self.NFFT, axis=1)[:, b_lo:b_hi]) ** 2
        return p, b_lo

    def decode(self, audio: np.ndarray) -> list[Decode]:
        audio = np.asarray(audio, dtype=np.float64)
        p, b_lo = self._spectra(audio)
        if p is None:
            return []
        noise = float(np.median(p)) or 1e-12
        p = p / noise
        nfr, nb = p.shape
        sgn = (2 * SYNC - 1).astype(np.float32)
        k4 = 4 * np.arange(NSYM)
        max_s = min(nfr - k4[-1] - 1, int(3.5 * SAMPLE_RATE / self.HOP))
        cands = []
        for s in range(0, max_s):
            x = p[s + k4]                                   # (162, nb)
            a0, a1, a2, a3 = x[:, :-6], x[:, 2:-4], x[:, 4:-2], x[:, 6:]
            # spectra are in units of the noise: the sync sum alone is the score
            sc = (sgn @ ((a1 + a3) - (a0 + a2))) / NSYM
            for b in np.argsort(sc)[-6:]:
                cands.append((float(sc[b]), s, int(b)))
        cands.sort(reverse=True)
        picked = []
        for sc, s, b in cands:
            if sc < 0.5:
                break
            if any(abs(b - b2) <= 2 for _sc, _s, b2 in picked):
                continue
            picked.append((sc, s, b))
            if len(picked) >= self.MAX_CAND:
                break
        out, seen = [], set()
        for sc, s, b in picked:
            res = self._try(p, s, b, b_lo)
            if res is None or res[0] in seen:
                continue
            seen.add(res[0])
            text, snr, dt, freq = res
            out.append(Decode("WSPR", snr, dt, freq, text, sc))
        return out

    def _try(self, p, s, b, b_lo):
        best = None
        for ds in (0, -1, 1):
            for db in (0, -1, 1):
                s2, b2 = s + ds, b + db
                if s2 < 0 or b2 < 0 or b2 + 6 >= p.shape[1] or s2 + 4 * (NSYM - 1) >= p.shape[0]:
                    continue
                x = p[s2 + 4 * np.arange(NSYM)][:, [b2, b2 + 2, b2 + 4, b2 + 6]]
                amp = np.sqrt(x)
                rows = np.arange(NSYM)
                d = amp[rows, SYNC + 2] - amp[rows, SYNC]
                sig = float(np.sqrt(np.mean(d * d))) or 1.0
                llr = np.empty(NSYM)
                llr[:] = d[PERM] * (3.0 / sig)              # de-interleave: channel bit p sits at PERM[p]
                v = fano(llr)
                if v is None:
                    continue
                text = unpack(v, self.hashes)
                if text is None:
                    continue
                tone = np.take_along_axis(x, (SYNC + 2 * conv_interleaved(v))[:, None], axis=1)[:, 0]
                snr = 10 * math.log10(max(float(np.mean(tone)) - 1.0, 1e-3)) + self.SNR_CAL
                dt = s2 * self.HOP / SAMPLE_RATE - START
                freq = (b2 + b_lo) * SAMPLE_RATE / self.NFFT + 1.5 * DF
                best = (text, int(round(snr)), round(dt, 1), round(freq, 1))
                return best
        return best


def conv_interleaved(bits50: int) -> np.ndarray:
    inter = np.zeros(NSYM, dtype=np.int8)
    inter[PERM] = conv_encode(bits50)
    return inter


def decode(audio: np.ndarray) -> list[Decode]:
    return Decoder().decode(audio)
