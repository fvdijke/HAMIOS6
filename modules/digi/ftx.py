"""
FT8 and FT4 decoder (receive only), in numpy.

The method follows ft8_lib by Karlis Goba (MIT licence, github.com/kgoba/ft8_lib):
1. a waterfall of the slot: an FFT per half symbol, with half-tone bins;
2. candidates: places where the Costas sync tones stand out above their
   neighbours in time and frequency;
3. per candidate the likelihood of each of the 174 code bits, then belief
   propagation over the LDPC(174,91) code, a CRC check and unpacking.
All candidates go through the LDPC decoder together (numpy arrays), so a full
slot takes well under a second.

Audio: mono float, 12 000 samples/s, starting at the slot boundary (hh:mm:00,
:15, :30, :45 for FT8). DT in the results is then the time offset as WSJT-X
shows it (a signal that starts 0.5 s into the slot has DT 0.0).

The encoder (encode / synth) is used by the tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import ftx_tables as T
from .ftx_message import CallsignHashes, pack, unpack

SAMPLE_RATE = 12000


@dataclass(frozen=True)
class Mode:
    name: str
    symbol_period: float       # s
    slot: float                # s
    tones: int
    nn: int                    # channel symbols
    bits_per_symbol: int
    start: float               # nominal signal start in the slot (s)
    sync: tuple                # ((symbol index, tone), ...)
    data: tuple                # symbol index of each data symbol
    gray: tuple

    @property
    def tone_spacing(self) -> float:
        return 1.0 / self.symbol_period


def _ft8_mode() -> Mode:
    sync = tuple((36 * m + k, T.FT8_COSTAS[k]) for m in range(3) for k in range(7))
    data = tuple(k + (7 if k < 29 else 14) for k in range(58))
    return Mode("FT8", 0.160, 15.0, 8, 79, 3, 0.5, sync, data, T.FT8_GRAY)


def _ft4_mode() -> Mode:
    sync = tuple((1 + 33 * m + k, T.FT4_COSTAS[m][k]) for m in range(4) for k in range(4))
    data = tuple(k + (5 if k < 29 else 9 if k < 58 else 13) for k in range(87))
    return Mode("FT4", 0.048, 7.5, 4, 105, 2, 0.5, sync, data, T.FT4_GRAY)


FT8 = _ft8_mode()
FT4 = _ft4_mode()
MODES = {"FT8": FT8, "FT4": FT4}


@dataclass
class Decode:
    mode: str
    snr: int          # dB in 2500 Hz, as WSJT-X
    dt: float         # s
    freq: float       # Hz (audio, lowest tone)
    text: str
    score: int = 0
    payload: int = field(default=0, repr=False)


# ── LDPC ───────────────────────────────────────────────────────────────────
class LdpcCode:
    """Sparse parity checks of a (174, K) LDPC code, laid out for batched belief propagation."""

    def __init__(self, mn_1based, n: int = 174):
        mn = np.array(mn_1based, dtype=np.int64) - 1                  # (N, 3) checks of each bit
        m = int(mn.max()) + 1
        rows = [[] for _ in range(m)]
        for bit in range(n):
            for c in mn[bit]:
                rows[c].append(bit)
        w = max(len(r) for r in rows)
        nm = np.full((m, w), -1, dtype=np.int64)
        for c, r in enumerate(rows):
            nm[c, :len(r)] = r
        self.N, self.M, self.W = n, m, w
        self.NM, self.MN = nm, mn
        self.NM_OK = nm >= 0
        self.NM_IDX = np.where(self.NM_OK, nm, 0)
        # for check m, entry j (bit n): which of n's three slots is m
        self.KK = np.zeros((m, w), dtype=np.int64)
        # for bit n, slot k (check m): which entry of m's row is n
        self.JJ = np.zeros((n, 3), dtype=np.int64)
        for c in range(m):
            for j in range(w):
                bit = nm[c, j]
                if bit >= 0:
                    self.KK[c, j] = int(np.where(mn[bit] == c)[0][0])
        for bit in range(n):
            for k in range(3):
                self.JJ[bit, k] = int(np.where(nm[mn[bit, k]] == bit)[0][0])
        self.EYE = np.eye(w, dtype=bool)


_N, _K, _M = 174, 91, 83
FT8_CODE = LdpcCode(T.LDPC_MN)
_GEN = np.array([[(row[j // 8] >> (7 - j % 8)) & 1 for j in range(_K)] for row in T.LDPC_GENERATOR],
                dtype=np.uint8)                              # (83, 91)


def _fast_tanh(x):
    x = np.clip(x, -4.97, 4.97)
    x2 = x * x
    return x * (945.0 + x2 * (105.0 + x2)) / (945.0 + x2 * (420.0 + x2 * 15.0))


def _fast_atanh(x):
    x2 = x * x
    return x * (945.0 + x2 * (-735.0 + x2 * 64.0)) / (945.0 + x2 * (-1050.0 + x2 * 225.0))


def _parity_errors(plain, code: LdpcCode = FT8_CODE):
    """plain (C, 174) of 0/1 -> number of failed parity checks per row (C,)."""
    bits = np.where(code.NM_OK, plain[:, code.NM_IDX], 0)       # (C, M, W)
    return (bits.sum(axis=2) & 1).sum(axis=1)


def bp_decode(llr, max_iters: int = 25, code: LdpcCode = FT8_CODE):
    """Belief propagation for many codewords at once.

    llr: (C, 174) log(p1/p0). Returns (bits (C, 174) uint8, errors (C,) int).
    """
    llr = np.asarray(llr, dtype=np.float64)
    c = llr.shape[0]
    n = code.N
    tov = np.zeros((c, n, 3))
    best = np.zeros((c, n), dtype=np.uint8)
    min_err = np.full(c, code.M)
    active = np.ones(c, dtype=bool)
    for _ in range(max_iters):
        total = llr + tov.sum(axis=2)
        plain = (total > 0).astype(np.uint8)
        zero = plain.sum(axis=1) == 0
        err = _parity_errors(plain, code)
        better = active & ~zero & (err < min_err)
        min_err = np.where(better, err, min_err)
        best[better] = plain[better]
        active &= ~zero & (err > 0)
        if not active.any():
            break
        # bit -> check messages
        tnm = total[:, code.NM_IDX] - np.take_along_axis(
            tov[:, code.NM_IDX, :], code.KK[None, :, :, None], axis=3)[..., 0]     # (C, M, W)
        toc = np.where(code.NM_OK, _fast_tanh(-tnm / 2.0), 1.0)
        # check -> bit: product over the other entries of the row
        loo = np.where(code.EYE[None, None], 1.0, toc[:, :, None, :]).prod(axis=3)   # (C, M, W)
        tmn = loo[:, code.MN, code.JJ]                                              # (C, 174, 3)
        new = -2.0 * _fast_atanh(tmn)
        tov = np.where(active[:, None, None], new, tov)
    return best, min_err


# ── CRC ────────────────────────────────────────────────────────────────────
def crc14(bits82) -> int:
    """CRC-14 (poly 0x2757) over 82 bits (77 payload bits + 5 zeros)."""
    r = 0
    for b in bits82:
        top = (r >> 13) & 1
        r = ((r << 1) & 0x3FFF)
        if top ^ int(b):
            r ^= 0x2757
    return r


def _bits(value: int, n: int) -> list[int]:
    return [(value >> (n - 1 - i)) & 1 for i in range(n)]


# ── encoder (tests) ────────────────────────────────────────────────────────
def encode(p77: int, mode: Mode = FT8) -> list[int]:
    """77-bit payload -> channel tones."""
    if mode is FT4:
        x = int.from_bytes(bytes(T.FT4_XOR), "big") >> 3
        p77 ^= x
    pb = _bits(p77, 77)
    a91 = pb + _bits(crc14(pb + [0] * 5), 14)
    parity = (_GEN.astype(np.int64) @ np.array(a91)) & 1
    cw = a91 + [int(v) for v in parity]
    tones = [0] * mode.nn
    for i, t in mode.sync:
        tones[i] = t
    b = mode.bits_per_symbol
    for k, i in enumerate(mode.data):
        v = 0
        for bit in cw[b * k:b * k + b]:
            v = 2 * v + bit
        tones[i] = mode.gray[v]
    return tones


def synth(tones, f0: float, mode: Mode = FT8, start: float | None = None, slot_len: float | None = None,
          amp: float = 1.0) -> np.ndarray:
    """Continuous-phase FSK audio of the tones, placed in a slot of silence."""
    sps = int(round(SAMPLE_RATE * mode.symbol_period))
    start = mode.start if start is None else start
    n = int(SAMPLE_RATE * (slot_len or mode.slot))
    out = np.zeros(n)
    freqs = np.repeat(f0 + np.asarray(tones) * mode.tone_spacing, sps)
    phase = 2 * np.pi * np.cumsum(freqs) / SAMPLE_RATE
    sig = amp * np.sin(phase)
    i0 = int(round(start * SAMPLE_RATE))
    lo, hi = max(i0, 0), min(i0 + len(sig), n)
    if hi > lo:
        out[lo:hi] = sig[lo - i0:hi - i0]
    return out


# ── decoder ────────────────────────────────────────────────────────────────
class Decoder:
    """Decodes FT8 or FT4 slots. Keep one per mode: it remembers callsigns for hashed calls."""

    TIME_OSR = 2
    FREQ_OSR = 2
    MIN_SCORE = 10
    MAX_CANDIDATES = 140
    LDPC_ITERS = 25
    SNR_OFFSET = -27.0      # 10*log10(tone spacing / 2500 Hz) for FT8, calibrated with the tests
    # Where symbol 0 may start, in symbols (DT = (t0 - 1) * symbol - start). FT8: -2.3 … +2.5 s.
    # FT4 needs its own range: with the same symbol count (FT8's -10…20) its 48 ms symbols only
    # allowed DT up to ~+0.3 s, so a little sound-card delay or clock offset lost every FT4
    # signal. Now -1.3 … +1.9 s: the whole 5 s signal still fits in the 7.3 s that is decoded.
    T0_RANGE = {"FT8": (-10, 20), "FT4": (-15, 50)}

    def __init__(self, mode: Mode | str = FT8, f_min: float = 200.0, f_max: float = 3000.0):
        self.mode = MODES[mode] if isinstance(mode, str) else mode
        self.f_min, self.f_max = f_min, f_max
        self.hashes = CallsignHashes()
        m = self.mode
        self.block = int(SAMPLE_RATE * m.symbol_period)
        self.sub = self.block // self.TIME_OSR
        self.nfft = self.block * self.FREQ_OSR
        i = np.arange(self.nfft)
        self.window = (2.0 / self.nfft) * np.sin(np.pi * i / self.nfft) ** 2
        self.max_blocks = int(m.slot / m.symbol_period)
        self.min_bin = int(f_min * m.symbol_period)
        self.max_bin = int(f_max * m.symbol_period) + 1

    # waterfall: uint8-scaled dB as ft8_lib, shape (blocks, time_osr, freq_osr, bins)
    def waterfall(self, audio) -> np.ndarray:
        x = np.asarray(audio, dtype=np.float64)
        nblocks = min(self.max_blocks, len(x) // self.block)
        nframes = nblocks * self.TIME_OSR
        x = x[:nframes * self.sub]
        padded = np.concatenate([np.zeros(self.nfft - self.sub), x])
        frames = np.lib.stride_tricks.sliding_window_view(padded, self.nfft)[::self.sub][:nframes]
        spec = np.fft.rfft(frames * self.window, axis=1)
        p = spec.real ** 2 + spec.imag ** 2
        bins = np.arange(self.min_bin, self.max_bin)
        src = bins[None, :] * self.FREQ_OSR + np.arange(self.FREQ_OSR)[:, None]   # (fosr, bins)
        db = 10.0 * np.log10(1e-12 + p[:, src])                                  # (frames, fosr, bins)
        scaled = np.clip(np.trunc(2.0 * db + 240.0), 0, 255)
        return scaled.reshape(nblocks, self.TIME_OSR, self.FREQ_OSR, len(bins))

    def candidates(self, wf: np.ndarray):
        m = self.mode
        nblocks, _, _, nbins = wf.shape
        nf = nbins - m.tones + 1
        found = []
        order = 0
        sync_len = 7 if m.tones == 8 else 4               # Costas length
        for ts in range(self.TIME_OSR):
            for fs in range(self.FREQ_OSR):
                a = wf[:, ts, fs, :].astype(np.int64)
                for t0 in range(*self.T0_RANGE.get(m.name, (-10, 20))):
                    score = np.zeros(nf, dtype=np.int64)
                    navg = 0
                    for idx, (sym, tone) in enumerate(m.sync):
                        k = idx % sync_len
                        b = t0 + sym
                        if b < 0 or b >= nblocks:
                            continue
                        p = a[b, tone:tone + nf]
                        if tone > 0:
                            score += p - a[b, tone - 1:tone - 1 + nf]
                            navg += 1
                        if tone < m.tones - 1:
                            score += p - a[b, tone + 1:tone + 1 + nf]
                            navg += 1
                        if k > 0 and b > 0:
                            score += p - a[b - 1, tone:tone + nf]
                            navg += 1
                        if k + 1 < sync_len and b + 1 < nblocks:
                            score += p - a[b + 1, tone:tone + nf]
                            navg += 1
                    if navg == 0:
                        continue
                    sc = np.fix(score / navg).astype(np.int64)
                    for f in np.nonzero(sc >= self.MIN_SCORE)[0]:
                        found.append((-int(sc[f]), order, t0, int(f), ts, fs))
                        order += 1
        found.sort()
        return [(-s, t0, f, ts, fs) for s, _, t0, f, ts, fs in found[:self.MAX_CANDIDATES]]

    def _llr(self, wf, cands) -> np.ndarray:
        m = self.mode
        nblocks = wf.shape[0]
        out = np.zeros((len(cands), _N))
        data = np.array(m.data)
        gray = np.array(m.gray)
        bps = m.bits_per_symbol
        for ci, (_, t0, f, ts, fs) in enumerate(cands):
            blocks = t0 + data
            ok = (blocks >= 0) & (blocks < nblocks)
            s2 = np.zeros((len(data), m.tones))
            s2[ok] = wf[blocks[ok], ts, fs][:, f + gray] * 0.5 - 120.0
            idx = np.arange(m.tones)
            for bit in range(bps):
                one = ((idx >> (bps - 1 - bit)) & 1).astype(bool)
                l = s2[:, one].max(axis=1) - s2[:, ~one].max(axis=1)
                out[ci, bit::bps][:len(data)] = np.where(ok, l, 0.0)[:len(out[ci, bit::bps])]
        mean = out.mean(axis=1, keepdims=True)
        var = ((out - mean) ** 2).mean(axis=1, keepdims=True)
        var[var <= 0] = 1.0
        # as ft8_lib: scale so the variance is 24
        return out * np.sqrt(24.0 / var)

    def _snr(self, wf, cand, tones) -> int:
        _, t0, f, ts, fs = cand
        lin = 10.0 ** ((wf[:, ts, fs, :] * 0.5 - 120.0) / 10.0)
        noise = float(np.median(lin))
        sig = []
        for i, tone in enumerate(tones):
            b = t0 + i
            if 0 <= b < lin.shape[0]:
                sig.append(lin[b, f + tone])
        if not sig or noise <= 0:
            return -24
        ratio = float(np.mean(sig)) / noise - 1.0
        snr = 10.0 * np.log10(max(ratio, 1e-3)) + self.SNR_OFFSET + 10.0 * np.log10(self.mode.symbol_period / 0.16)
        return int(round(min(max(snr, -30.0), 40.0)))

    def decode(self, audio) -> list[Decode]:
        m = self.mode
        if len(audio) < self.block * (m.nn // 2):
            return []
        wf = self.waterfall(audio)
        if wf.shape[0] < m.nn // 2:
            return []
        cands = self.candidates(wf)
        if not cands:
            return []
        bits, errs = bp_decode(self._llr(wf, cands), self.LDPC_ITERS)
        out: list[Decode] = []
        seen: set[int] = set()
        xor = int.from_bytes(bytes(T.FT4_XOR), "big") >> 3
        for ci in np.nonzero(errs == 0)[0]:
            b = bits[ci]
            p77 = int("".join(map(str, b[:77])), 2)
            crc = int("".join(map(str, b[77:91])), 2)
            if crc14(list(b[:77]) + [0] * 5) != crc:
                continue
            if m is FT4:
                p77 ^= xor
            if p77 in seen:
                continue
            seen.add(p77)
            text = unpack(p77, self.hashes)
            if text is None:
                continue
            score, t0, f, ts, fs = cands[ci]
            freq = (self.min_bin + f + fs / self.FREQ_OSR) / m.symbol_period
            dt = (t0 + ts / self.TIME_OSR - 1) * m.symbol_period - m.start   # the FFT frame ends one symbol after the start
            out.append(Decode(m.name, self._snr(wf, cands[ci], encode(p77, m)), round(dt, 1),
                              round(freq), text, score, p77))
        out.sort(key=lambda d: d.freq)
        return out


def decode(audio, mode: Mode | str = FT8) -> list[Decode]:
    """One-off decode (no callsign memory between slots)."""
    return Decoder(mode).decode(audio)


__all__ = ["FT8", "FT4", "MODES", "Mode", "Decode", "Decoder", "decode", "encode", "synth", "pack",
           "unpack", "CallsignHashes", "SAMPLE_RATE"]
