"""
FM broadcast: stereo (pilot 19 kHz, L−R on 38 kHz) and RDS (57 kHz, 1187.5 bit/s).

    st = FmStereo(if_rate)           # after the WFM discriminator
    lr = st.process(mpx)             # float32 (n, 2) at 48 kHz, de-emphasised (50 µs)
    st.stereo                        # pilot found and used
    st.rds.ps / .rt / .pty / .pi / .tp / .ta / .ct

Everything is locked to the pilot: its analytic phasor u (from a narrow complex band-pass)
gives the 38 kHz carrier as u² and the 57 kHz RDS carrier as u³, without a PLL loop per sample.
The direct path is delayed by the band-pass group delay, so carrier and signal line up.

RDS chain: mix down with conj(u³) → decimate → 2.4 kHz low-pass → 19 kHz (16 samples a bit) →
undo the carrier phase (BPSK: from the square) → biphase matched filter → bit clock (strongest of
the 16 phases) → differential decoding → 26-bit blocks with the check word and offsets A/B/C/C'/D
→ groups 0A/0B (programme service name), 2A/2B (RadioText), 4A (clock time).
"""

from __future__ import annotations

import math

import numpy as np

from .dsp import AUDIO_RATE, FIR, DecimFIR, Resampler, lowpass

PILOT = 19_000.0
RDS_RATE = 19_000.0              # 16 samples per bit
BIT_SPS = 16
TAU = 50e-6                      # de-emphasis, Europe (75 µs in the Americas)
BLEND_LO, BLEND_HI = 10.0, 28.0  # pilot SNR (dB) for mono … full stereo (16 dB: about a third)

# ── RDS block code ─────────────────────────────────────────────────────────────
POLY = 0x5B9                     # g(x) = x^10 + x^8 + x^7 + x^5 + x^4 + x^3 + 1
OFFSETS = {"A": 0x0FC, "B": 0x198, "C": 0x168, "C'": 0x350, "D": 0x1B4}
_BY_OFFSET = {v: k for k, v in OFFSETS.items()}
_ORDER = {"A": 0, "B": 1, "C": 2, "C'": 2, "D": 3}

PTY_NAMES = ("", "News", "Current affairs", "Information", "Sport", "Education", "Drama", "Culture",
             "Science", "Varied", "Pop music", "Rock music", "Easy listening", "Light classical",
             "Serious classical", "Other music", "Weather", "Finance", "Children's", "Social affairs",
             "Religion", "Phone-in", "Travel", "Leisure", "Jazz", "Country", "National music", "Oldies",
             "Folk", "Documentary", "Alarm test", "Alarm")

# RDS character set (EN 50067 annex E): ASCII for 0x20–0x7E, these for 0x80–0x9F
_HIGH = "áàéèíìóòúùÑÇŞβ¡Ĳâäêëîïôöûüñçşğıĳ"


def check_word(info: int) -> int:
    reg = (info & 0xFFFF) << 10
    for bit in range(25, 9, -1):
        if reg & (1 << bit):
            reg ^= POLY << (bit - 10)
    return reg & 0x3FF


def encode_block(info: int, kind: str) -> int:
    """26-bit block (for tests and the test signal)."""
    return ((info & 0xFFFF) << 10) | (check_word(info) ^ OFFSETS[kind])


def block_kind(word: int) -> str | None:
    """Offset name if the 26-bit word is a valid block, else None."""
    return _BY_OFFSET.get((word & 0x3FF) ^ check_word(word >> 10))


def rds_char(c: int) -> str:
    if 0x20 <= c <= 0x7E:
        return chr(c)
    if 0x80 <= c <= 0x9F:
        return _HIGH[c - 0x80]
    return " "


class RdsDecoder:
    """Bits → blocks → groups. Fed with complex baseband at 19 kHz."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.pi = 0
        self.pty = 0
        self.tp = self.ta = False
        self.music = True
        self.ps_chars = [" "] * 8
        self.ps_seen = 0
        self.rt_chars = [" "] * 64
        self.rt_ab = -1
        self.ct = ""                 # "HH:MM" local time from group 4A
        self.groups = 0              # valid groups decoded
        self.synced = False
        # demodulator state
        self._rot = 0j
        self._hist = np.zeros(BIT_SPS - 1, np.float32)   # so every new sample gives exactly one filter output
        self._energy = np.zeros(BIT_SPS)
        self._count = 0
        self._last_bit = 0
        # block state
        self._reg = 0
        self._nbits = 0
        self._cands: list[tuple[int, int]] = []
        self._next = 0               # expected block index (0..3) when synced
        self._since = 0              # bits since the last block boundary
        self._bad = 0
        self._group: list[int | None] = [None] * 4

    # ── text ──
    @property
    def ps(self) -> str:
        return "".join(self.ps_chars).strip() if self.ps_seen else ""

    @property
    def rt(self) -> str:
        s = "".join(self.rt_chars)
        return s.split("\r")[0].strip()

    @property
    def pty_name(self) -> str:
        return PTY_NAMES[self.pty] if 0 <= self.pty < len(PTY_NAMES) else ""

    # ── baseband → bits ──
    def process(self, x: np.ndarray):
        if len(x) == 0:
            return
        sq = complex(np.sum(x.astype(np.complex128) ** 2))
        self._rot = 0.95 * self._rot + 0.05 * sq / (abs(sq) + 1e-30)
        phi = 0.5 * math.atan2(self._rot.imag, self._rot.real)
        s = (x * np.exp(-1j * phi)).real.astype(np.float32)
        z = np.concatenate((self._hist, s))
        self._hist = z[-(BIT_SPS - 1):]
        # y[n] = Σ first half − Σ second half of the 16 samples ending at n (biphase matched filter)
        c = np.concatenate(([0.0], np.cumsum(z, dtype=np.float64)))
        h = BIT_SPS // 2
        n = np.arange(BIT_SPS, len(z) + 1)
        y = (c[n - h] - c[n - BIT_SPS]) - (c[n] - c[n - h])
        idx = (self._count + np.arange(len(y))) % BIT_SPS
        e = np.bincount(idx, weights=np.abs(y), minlength=BIT_SPS)
        self._energy = 0.97 * self._energy + e
        best = int(np.argmax(self._energy))
        for k in np.nonzero(idx == best)[0]:
            b = 1 if y[k] > 0 else 0
            self._bit(b ^ self._last_bit)                  # differential decoding
            self._last_bit = b
        self._count = (self._count + len(y)) % BIT_SPS

    # ── bits → blocks ──
    def _bit(self, b: int):
        self._reg = ((self._reg << 1) | b) & 0x3FFFFFF
        self._nbits += 1
        if not self.synced:
            if self._nbits < 26:
                return
            kind = block_kind(self._reg)
            if kind is None:
                return
            i = _ORDER[kind]
            for pos, j in self._cands:
                dist = self._nbits - pos
                if dist % 26 == 0 and dist // 26 <= 6 and (j + dist // 26) % 4 == i:
                    self.synced = True
                    self._bad = 0
                    self._group = [None] * 4
                    self._take(i, self._reg)
                    self._since = 0
                    self._next = (i + 1) % 4
                    self._cands.clear()
                    return
            self._cands = [(p, j) for p, j in self._cands if self._nbits - p < 26 * 7] + [(self._nbits, i)]
            return
        self._since += 1
        if self._since < 26:
            return
        self._since = 0
        kind = block_kind(self._reg)
        i = self._next
        self._next = (i + 1) % 4
        if kind is not None and _ORDER[kind] == i:
            self._bad = max(0, self._bad - 1)
            self._take(i, self._reg)
        else:
            self._bad += 1
            self._take(i, None)
            if self._bad > 12:                             # lost the block clock
                self.synced = False
                self._cands.clear()

    def _take(self, i: int, word: int | None):
        if i == 0:
            self._group = [None] * 4
        self._group[i] = None if word is None else (word >> 10) & 0xFFFF
        if i == 3:
            self._decode(self._group)

    # ── groups ──
    def _decode(self, g: list[int | None]):
        a, b, c, d = g
        if a is not None:
            self.pi = a
        if b is None:
            return
        self.groups += 1
        gtype, ver = b >> 12, (b >> 11) & 1
        self.tp = bool((b >> 10) & 1)
        self.pty = (b >> 5) & 31
        if ver == 1 and c is not None:
            self.pi = c                                    # version B: block C repeats the PI
        if gtype == 0 and d is not None:
            self.ta = bool((b >> 4) & 1)
            self.music = bool((b >> 3) & 1)
            seg = b & 3
            self.ps_chars[seg * 2] = rds_char(d >> 8)
            self.ps_chars[seg * 2 + 1] = rds_char(d & 0xFF)
            self.ps_seen |= 1 << seg
        elif gtype == 2:
            ab = (b >> 4) & 1
            if ab != self.rt_ab:
                if self.rt_ab != -1:
                    self.rt_chars = [" "] * 64
                self.rt_ab = ab
            seg = b & 15
            if ver == 0 and c is not None and d is not None:
                for k, v in enumerate((c >> 8, c & 0xFF, d >> 8, d & 0xFF)):
                    self.rt_chars[seg * 4 + k] = "\r" if v == 0x0D else rds_char(v)
            elif ver == 1 and d is not None:
                for k, v in enumerate((d >> 8, d & 0xFF)):
                    self.rt_chars[seg * 2 + k] = "\r" if v == 0x0D else rds_char(v)
        elif gtype == 4 and ver == 0 and c is not None and d is not None:
            hour = ((c & 1) << 4) | (d >> 12)
            minute = (d >> 6) & 63
            off = (d & 31) * 30 * (-1 if (d >> 5) & 1 else 1)
            if hour < 24 and minute < 60:
                t = (hour * 60 + minute + off) % (24 * 60)
                self.ct = f"{t // 60:02d}:{t % 60:02d}"


class _DeEmph:
    """One-pole low-pass as a short FIR with its own history."""

    def __init__(self, rate: float, tau: float = TAU):
        alpha = 1 - math.exp(-1 / (rate * tau))
        k = int(min(max(2, 5 / alpha), 400))
        h = alpha * (1 - alpha) ** np.arange(k)
        self.h = (h / h.sum()).astype(np.float32)
        self.hist = np.zeros(k - 1, np.float32)

    def process(self, a: np.ndarray) -> np.ndarray:
        z = np.concatenate((self.hist, a))
        self.hist = z[len(z) - len(self.hist):]
        return np.convolve(z, self.h, mode="valid").astype(np.float32)


class _Delay:
    def __init__(self, n: int):
        self.buf = np.zeros(n, np.float32)

    def process(self, x: np.ndarray) -> np.ndarray:
        if not len(self.buf):
            return x
        z = np.concatenate((self.buf, x))
        self.buf = z[len(x):]
        return z[:len(x)]


class FmStereo:
    """Multiplex (WFM discriminator output, ±1 = ±75 kHz) → stereo audio and RDS."""

    def __init__(self, rate: float, stereo: bool = True, rds: bool = True):
        self.rate = r = float(rate)
        self.allow_stereo = stereo
        self.allow_rds = rds and r >= 2 * 60_000
        self.stereo = False
        self.blend = 0.0                 # 0 = mono … 1 = full stereo (follows the pilot's signal-to-noise)
        self.pilot_snr = 0.0             # dB, in the pilot band-pass
        self.pilot_level = 0.0
        self._quality = 0.0
        L = 255
        n = np.arange(L) - (L - 1) / 2
        self.pilot_bp = FIR((lowpass(L, 900 / r) * np.exp(2j * np.pi * PILOT / r * n)).astype(np.complex64))
        self.delay = _Delay((L - 1) // 2)
        self.lp_m = FIR(lowpass(L, 15_000 / r).astype(np.complex64))
        self.lp_s = FIR(lowpass(L, 15_000 / r).astype(np.complex64))
        self.de = (_DeEmph(r), _DeEmph(r))
        self.res = (Resampler(r, AUDIO_RATE), Resampler(r, AUDIO_RATE))
        self._lag = max(1, int(r * 0.004))
        self._lag_ph = np.exp(-2j * np.pi * PILOT / r * self._lag)
        self._u_tail = np.zeros(0, np.complex64)
        self.rds = RdsDecoder()
        if self.allow_rds:
            d = max(1, int(r // 25_000))
            from .dsp import _factors
            st = _factors(d) or [d]
            self.rds_dec = [DecimFIR(k) for k in st]
            rr = r / int(np.prod(st))
            self.rds_lp = FIR(lowpass(int(rr / 300) | 1, 2_400 / rr).astype(np.complex64))
            self.rds_res = (Resampler(rr, RDS_RATE), Resampler(rr, RDS_RATE))

    def process(self, mpx: np.ndarray) -> np.ndarray:
        mpx = mpx.astype(np.float32)
        z = self.pilot_bp.process(mpx.astype(np.complex64))
        m = self.delay.process(mpx)
        mag = np.abs(z)
        u = z / (mag + 1e-12)
        self._track_pilot(u, float(np.mean(mag)) if len(mag) else 0.0)
        if len(mag) > 16:
            # pilot SNR from its amplitude ripple: noise power ≈ 2 × variance of |z|
            s = float(np.mean(mag)) ** 2 / (2 * float(np.var(mag)) + 1e-20)
            self.pilot_snr = 0.8 * self.pilot_snr + 0.2 * 10 * math.log10(s + 1e-12)
        # stereo blend: L−R carries far more noise than mono, so narrow the stereo image on weak signals
        want = min(1.0, max(0.0, (self.pilot_snr - BLEND_LO) / (BLEND_HI - BLEND_LO))) if self.stereo else 0.0
        self.blend = 0.85 * self.blend + 0.15 * want
        mono = self.lp_m.process(m.astype(np.complex64)).real
        if self.stereo:
            u2 = u * u
            # transmitted: pilot sin θ, L−R on sin 2θ; the band-pass gives u = e^{j(θ−π/2)}, so sin 2θ = −Im(u²)
            side = self.lp_s.process((m * (-2.0 * u2.imag)).astype(np.complex64)).real * self.blend
            left, right = mono + side, mono - side
        else:
            left = right = mono
        if self.allow_rds and len(m):
            bb = (m * np.conj(u * u * u)).astype(np.complex64)
            for st in self.rds_dec:
                bb = st.process(bb)
            bb = self.rds_lp.process(bb)
            re = self.rds_res[0].process(bb.real)
            im = self.rds_res[1].process(bb.imag)
            k = min(len(re), len(im))
            self.rds.process((re[:k] + 1j * im[:k]).astype(np.complex64))
        lo = self.res[0].process(self.de[0].process(left.astype(np.float32)))
        ro = self.res[1].process(self.de[1].process(right.astype(np.float32)))
        k = min(len(lo), len(ro))
        return np.column_stack((lo[:k], ro[:k])).astype(np.float32)

    def _track_pilot(self, u: np.ndarray, level: float):
        """Stereo when a steady 19 kHz tone is there: its phase keeps step over a few ms (noise does not)."""
        uu = np.concatenate((self._u_tail, u))
        self._u_tail = uu[-self._lag:]
        if len(uu) > self._lag:
            q = abs(np.mean(uu[self._lag:] * np.conj(uu[:-self._lag]) * self._lag_ph))
            self._quality = 0.7 * self._quality + 0.3 * float(q)
        self.pilot_level = 0.8 * self.pilot_level + 0.2 * level
        on = self._quality > (0.6 if self.stereo else 0.8) and self.pilot_level > 0.008
        self.stereo = bool(on and self.allow_stereo)
