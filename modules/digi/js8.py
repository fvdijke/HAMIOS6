"""
JS8Call (Normal submode) decoder and encoder.

The waveform is FT8's: 79 symbols of 0.16 s, 8-FSK with 6.25 Hz spacing,
start 0.5 s into the 15 s period, Costas arrays at symbols 0, 36 and 72.
JS8 uses its own Costas array (4,2,5,6,1,3,0), no Gray code, the (174,87)
LDPC code with 72 frame bits + 3 transmission flags + a 12-bit CRC (polynomial
0xC06, XOR 42). The frame itself is unpacked by js8_message.

The decoder re-uses the FT8 decoder (waterfall, sync search, soft bits and
belief propagation) with the JS8 code.
"""

from __future__ import annotations

import numpy as np

from . import js8_message as JM
from . import js8_tables as T8
from . import ftx

COSTAS = (4, 2, 5, 6, 1, 3, 0)
JS8 = ftx.Mode("JS8Call", 0.160, 15.0, 8, 79, 3, 0.5,
               tuple((36 * m + k, COSTAS[k]) for m in range(3) for k in range(7)),
               tuple(k + (7 if k < 29 else 14) for k in range(58)),
               tuple(range(8)))                                   # natural binary, no Gray
CODE = ftx.LdpcCode(T8.MN)
COLORDER = np.array(T8.COLORDER)
GEN = np.array([[int(c) for c in bin(int(h, 16))[2:].zfill(88)[:87]] for h in T8.GEN_HEX], dtype=np.uint8)


def crc12(bits88) -> int:
    """Augmented CRC-12, polynomial 0xC06, over 88 bits (frame, flags, zeros)."""
    r = 0
    for b in bits88:
        top = (r >> 11) & 1
        r = ((r << 1) | int(b)) & 0xFFF
        if top:
            r ^= 0xC06
    return r


def payload_crc(bits72, flags: int) -> int:
    fl = [(flags >> 2) & 1, (flags >> 1) & 1, flags & 1]
    return crc12(list(bits72) + fl + [0] * 13) ^ 42


def encode(bits72, flags: int = JM.FIRST | JM.LAST) -> list[int]:
    """72 frame bits -> 79 tones."""
    fl = [(flags >> 2) & 1, (flags >> 1) & 1, flags & 1]
    c = payload_crc(bits72, flags)
    msg = np.array(list(bits72) + fl + [(c >> (11 - i)) & 1 for i in range(12)], dtype=np.uint8)
    itmp = np.concatenate([GEN.dot(msg) % 2, msg])
    cw = np.zeros(174, dtype=np.uint8)
    cw[COLORDER] = itmp
    tones = [0] * 79
    for sym, tone in JS8.sync:
        tones[sym] = tone
    for j, sym in enumerate(JS8.data):
        tones[sym] = int(4 * cw[3 * j] + 2 * cw[3 * j + 1] + cw[3 * j + 2])
    return tones


def synth(tones, f0: float, start: float | None = None, **kw) -> np.ndarray:
    return ftx.synth(tones, f0, JS8, start=start, **kw)


class Decoder(ftx.Decoder):
    def __init__(self):
        super().__init__(JS8)

    def decode(self, audio) -> list[ftx.Decode]:
        m = self.mode
        if len(audio) < self.block * (m.nn // 2):
            return []
        wf = self.waterfall(audio)
        if wf.shape[0] < m.nn // 2:
            return []
        cands = self.candidates(wf)
        if not cands:
            return []
        bits, errs = ftx.bp_decode(self._llr(wf, cands), self.LDPC_ITERS, CODE)
        out, seen = [], set()
        for ci in np.nonzero(errs == 0)[0]:
            msg = bits[ci][COLORDER][87:]                       # systematic part
            b72 = [int(x) for x in msg[:72]]
            flags = int(msg[72]) << 2 | int(msg[73]) << 1 | int(msg[74])
            crc = int("".join(map(str, msg[75:87])), 2)
            if payload_crc(b72, flags) != crc:
                continue
            key = (tuple(b72), flags)
            if key in seen:
                continue
            seen.add(key)
            text = JM.unpack(b72, flags)
            if text is None:
                continue
            score, t0, f, ts, fs = cands[ci]
            freq = (self.min_bin + f + fs / self.FREQ_OSR) / m.symbol_period
            dt = (t0 + ts / self.TIME_OSR - 1) * m.symbol_period - m.start
            out.append(ftx.Decode(m.name, self._snr(wf, cands[ci], encode(b72, flags)), round(dt, 1) + 0.0,
                                  round(freq), text, score, flags))
        out.sort(key=lambda d: d.freq)
        return out


def decode(audio) -> list[ftx.Decode]:
    return Decoder().decode(audio)
