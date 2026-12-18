"""
JT9 (JT9A) decoder and encoder.

Protocol (as WSJT-X): 72-bit message (jt_message) + 31 zero tail bits,
convolutional code K=32 r=1/2 (same code as WSPR) -> 206 bits (+1 zero bit),
interleaved by 8-bit bit reversal, 3 bits per symbol, Gray coded, data tones
1..8; 16 sync symbols on tone 0. 85 symbols of 6912 samples at 12 kHz
(0.576 s), tone spacing 12000/6912 = 1.736 Hz, start 1 s into the minute.

Written from the protocol description; no WSJT-X code is used.
"""

from __future__ import annotations

import math

import numpy as np

from . import jt_message as M
from .ftx import Decode
from .wspr import POLY1, POLY2, _bitrev8, _parity, fano

SAMPLE_RATE = 12000
NSPS = 6912
DF = SAMPLE_RATE / NSPS
NSYM = 85
START = 1.0
SYNC_POS = [p - 1 for p in (1, 2, 5, 10, 16, 23, 33, 35, 51, 52, 55, 60, 66, 73, 83, 85)]
DATA_POS = [i for i in range(NSYM) if i not in SYNC_POS]
J0 = np.array([j for j in (_bitrev8(i) for i in range(256)) if j <= 205], dtype=np.int32)


def _gray(n: int) -> int:
    return n ^ (n >> 1)


_INV_GRAY = {_gray(v): v for v in range(8)}


def conv_encode(bits: list[int]) -> list[int]:
    out, state = [], 0
    for b in bits:
        state = ((state << 1) | b) & 0xFFFFFFFF
        out += [_parity(state & POLY1), _parity(state & POLY2)]
    return out


def encode(text: str) -> np.ndarray:
    """Message -> 85 tones 0..8."""
    sym = M.pack(text)
    bits = [(x >> (5 - i)) & 1 for x in sym for i in range(6)] + [0] * 31
    cb = conv_encode(bits)                       # 206
    inter = [0] * 207
    for i in range(206):
        inter[J0[i]] = cb[i]
    vals = [(inter[3 * k] << 2) | (inter[3 * k + 1] << 1) | inter[3 * k + 2] for k in range(69)]
    tones = np.zeros(NSYM, dtype=np.int8)
    tones[DATA_POS] = [_gray(v) + 1 for v in vals]
    return tones


def synth(tones, freq: float, start: float = START, length: float = 60.0, amp: float = 1.0) -> np.ndarray:
    """Continuous-phase 9-FSK at 12 kHz; freq = tone 0."""
    out = np.zeros(int(length * SAMPLE_RATE))
    f = np.repeat(freq + np.asarray(tones) * DF, NSPS)
    phase = 2 * np.pi * np.cumsum(f) / SAMPLE_RATE
    i0 = int(round(start * SAMPLE_RATE))
    n = min(len(f), len(out) - i0)
    out[i0:i0 + n] = amp * np.sin(phase[:n])
    return out


# bit j (MSB first) of the 3-bit value behind tone t (1..8)
_TONE_BITS = np.array([[(_INV_GRAY[t] >> (2 - j)) & 1 for j in range(3)] for t in range(8)], dtype=bool)


class Decoder:
    HOP = NSPS // 4
    NFFT = 2 * NSPS                         # half-tone bins
    F_LO, F_HI = 200.0, 2900.0
    MAX_CAND = 40
    SNR_CAL = -31.5

    def __init__(self):
        self._win = np.hanning(NSPS)

    def _spectra(self, audio):
        nfr = (len(audio) - NSPS) // self.HOP + 1
        if nfr <= 4 * (NSYM - 1) + 1:
            return None, 0
        b_lo = int(self.F_LO * self.NFFT / SAMPLE_RATE)
        b_hi = int((self.F_HI + 9 * DF) * self.NFFT / SAMPLE_RATE)
        idx = np.arange(NSPS)[None, :] + self.HOP * np.arange(nfr)[:, None]
        p = np.empty((nfr, b_hi - b_lo), dtype=np.float32)
        for s in range(0, nfr, 64):
            fr = audio[idx[s:s + 64]] * self._win
            p[s:s + 64] = np.abs(np.fft.rfft(fr, self.NFFT, axis=1)[:, b_lo:b_hi]) ** 2
        return p, b_lo

    def decode(self, audio) -> list[Decode]:
        audio = np.asarray(audio, dtype=np.float64)
        p, b_lo = self._spectra(audio)
        if p is None:
            return []
        p = p / (float(np.median(p)) or 1e-12)
        nfr, nb = p.shape
        sync = 4 * np.array(SYNC_POS)
        data = 4 * np.array(DATA_POS)
        max_s = min(nfr - 4 * (NSYM - 1) - 1, int(4.0 * SAMPLE_RATE / self.HOP))
        nbt = nb - 18                           # tone 0 bins with all 9 tones inside
        cands = []
        for s in range(max_s):
            sc = p[s + sync, :nbt].mean(axis=0) - p[s + data, :nbt].mean(axis=0)
            for b in np.argsort(sc)[-8:]:
                cands.append((float(sc[b]), s, int(b)))
        cands.sort(reverse=True)
        picked = []
        for sc, s, b in cands:
            if sc < 1.2:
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
            out.append(Decode("JT9", snr, dt, freq, text, sc))
        return out

    def _try(self, p, s, b, b_lo):
        data = np.array(DATA_POS)
        for ds in (0, -1, 1):
            for db in (0, -1, 1):
                s2, b2 = s + ds, b + db
                if s2 < 0 or b2 < 0 or b2 + 16 >= p.shape[1] or s2 + 4 * (NSYM - 1) >= p.shape[0]:
                    continue
                x = p[s2 + 4 * data][:, b2 + 2 * np.arange(1, 9)]          # (69, 8) tones 1..8
                amp = np.sqrt(x)
                llr = np.empty((69, 3))
                for j in range(3):
                    one = np.where(_TONE_BITS[:, j], amp, -np.inf).max(axis=1)
                    zero = np.where(~_TONE_BITS[:, j], amp, -np.inf).max(axis=1)
                    llr[:, j] = one - zero
                l207 = llr.reshape(-1)
                l207 = l207 * (3.0 / (float(np.sqrt(np.mean(l207 * l207))) or 1.0))
                v = fano(l207[J0], max_cycles=8000, nmsg=72, ntail=31)
                if v is None:
                    continue
                text = M.unpack([(v >> (66 - 6 * i)) & 63 for i in range(12)])
                if text is None:
                    continue
                tones = encode(text)
                sig = float(np.mean(p[s2 + 4 * np.arange(NSYM), b2 + 2 * tones.astype(int)]))
                snr = 10 * math.log10(max(sig - 1.0, 1e-3)) + self.SNR_CAL
                dt = s2 * self.HOP / SAMPLE_RATE - START
                freq = (b2 + b_lo) * SAMPLE_RATE / self.NFFT
                return text, int(round(snr)), round(dt, 1), round(freq)
        return None


def decode(audio) -> list[Decode]:
    return Decoder().decode(audio)
