"""
HAMIOS 6 — SDR signal chain in numpy (no scipy).

    rx = Demod(fs=2_000_000)
    rx.set(offset=+25_000, mode="AM", bw=8000)
    audio = rx.process(iq)          # float32 at AUDIO_RATE (48 kHz), level about ±0.5
    rx.level_db                     # channel power, dBFS (S-meter, squelch)

Chain: shift the wanted signal to 0 Hz (NCO) → decimate in stages (polyphase FIR, each stage
≤ 8×) to about 50 kHz (WFM: about 250 kHz) → channel filter (complex band-pass for SSB) →
demodulate → AGC → resample to 48 kHz. Every stage keeps its history, so blocks of any size
join without clicks.
"""

from __future__ import annotations

import math
import threading

import numpy as np

AUDIO_RATE = 48_000
MODES = ("AM", "SAM", "FM", "WFM", "USB", "LSB", "CW", "DSB")
BANDWIDTHS = {   # (choices Hz, default)
    "AM": ([3000, 5000, 6000, 8000, 10000], 8000),
    "SAM": ([3000, 5000, 6000, 8000, 10000], 6000),
    "FM": ([6000, 10000, 12500, 15000, 25000], 12500),
    "WFM": ([150000, 200000, 250000], 200000),
    "USB": ([1800, 2400, 2700, 3000, 3600], 2700),
    "LSB": ([1800, 2400, 2700, 3000, 3600], 2700),
    "CW": ([100, 250, 500, 1000], 500),
    "DSB": ([3000, 5000, 6000, 8000], 6000),
}
CW_PITCH = 700
SSB_LOW = 200            # Hz: lower edge of the SSB passband


def lowpass(ntaps: int, cutoff: float) -> np.ndarray:
    """Windowed-sinc low-pass; cutoff as a fraction of the sample rate (0 … 0.5)."""
    n = np.arange(ntaps) - (ntaps - 1) / 2
    h = 2 * cutoff * np.sinc(2 * cutoff * n)
    h *= np.blackman(ntaps)
    return (h / h.sum()).astype(np.float32)


class DecimFIR:
    """Polyphase decimate-by-D FIR with history (complex in, complex out)."""

    def __init__(self, d: int, taps: np.ndarray | None = None, cic: bool = False):
        self.d = d
        self.cic = cic and taps is None and d > 1
        if self.cic:
            box = np.ones(d) / d
            taps = np.convolve(np.convolve(box, box), box)
        # steep enough that strong neighbours (FM band: 200 kHz away) do not fold back into the channel
        self.h = taps if taps is not None else lowpass(max(31, 16 * d + 1), 0.42 / d)
        self.hist = np.zeros(len(self.h) - 1, np.complex64)

    def process(self, x: np.ndarray) -> np.ndarray:
        if self.d == 1 and len(self.h) == 1:
            return x
        z = np.concatenate((self.hist, x))
        L, D = len(self.h), self.d
        m = (len(z) - L) // D + 1
        if m <= 0:
            self.hist = z
            return np.zeros(0, np.complex64)
        if self.cic:                                       # short kernel: one C convolution is faster than the loop
            y = np.convolve(z, self.h, mode="valid")[::D][:m].astype(np.complex64)
            self.hist = z[m * D:]
            return y
        y = np.zeros(m, np.complex64)
        stop = (m - 1) * D + 1
        for k in range(L):                                 # y[i] = Σ h[k] · z[i·D + L-1-k]
            s = L - 1 - k
            y += self.h[k] * z[s:s + stop:D]
        self.hist = z[m * D:]
        return y


class FIR:
    """Plain FIR with history (complex or real taps)."""

    def __init__(self, taps: np.ndarray):
        self.h = taps
        self.hist = np.zeros(len(taps) - 1, np.complex64)

    def process(self, x: np.ndarray) -> np.ndarray:
        if len(x) == 0:
            return x
        z = np.concatenate((self.hist, x))
        y = np.convolve(z, self.h, mode="valid").astype(np.complex64)
        self.hist = z[len(z) - (len(self.h) - 1):] if len(self.h) > 1 else self.hist
        return y


def _factors(d: int) -> list[int] | None:
    out = []
    for p in (8, 7, 6, 5, 4, 3, 2):
        while d % p == 0 and d > 1:
            out.append(p)
            d //= p
    return out if d == 1 else None


def plan(fs: int, target: int) -> tuple[int, list[int]]:
    """Total decimation and its stages: fs/D at least target, at most 1.6× target, stages ≤ 8."""
    best = None
    for d in range(1, fs // target + 1):
        rate = fs / d
        if rate < target:
            break
        if rate > target * 1.6:
            continue
        f = _factors(d) if d > 1 else []
        if f is not None:
            best = (d, sorted(f, reverse=True))
    if best is None:                                        # nothing tidy: plain stages of 2
        d, st = 1, []
        while fs / (d * 2) >= target:
            d *= 2
            st.append(2)
        best = (d, st)
    return best


class Resampler:
    """Linear resampler with phase kept between blocks (after the audio low-pass: good enough)."""

    def __init__(self, fin: float, fout: float):
        self.step = fin / fout
        self.pos = 0.0
        self.last = 0.0

    def process(self, x: np.ndarray) -> np.ndarray:
        if len(x) == 0:
            return x.astype(np.float32)
        z = np.concatenate(([self.last], x))
        n = int(math.floor((len(z) - 1 - self.pos) / self.step)) + 1
        idx = self.pos + np.arange(n) * self.step
        idx = idx[idx <= len(z) - 1]
        y = np.interp(idx, np.arange(len(z)), z)
        self.pos = idx[-1] + self.step - (len(z) - 1) if len(idx) else self.pos - (len(z) - 1)
        self.last = z[-1]
        return y.astype(np.float32)


class AGC:
    """Block-wise AGC: gain from the peak of every 5 ms, fast attack, slow decay, interpolated."""

    def __init__(self, rate: float, target: float = 0.35, decay_s: float = 0.6, max_gain: float = 1e5):
        self.n = max(1, int(rate * 0.005))
        self.target = target
        self.decay = math.exp(-0.005 / decay_s)
        self.max_gain = max_gain
        self.env = 1e-4
        self.gain = 1.0

    def process(self, x: np.ndarray) -> np.ndarray:
        if len(x) == 0:
            return x
        nb = len(x) // self.n + (1 if len(x) % self.n else 0)
        gains = np.empty(nb + 1, np.float32)
        gains[0] = self.gain
        for i in range(nb):
            pk = float(np.max(np.abs(x[i * self.n:(i + 1) * self.n])))
            self.env = pk if pk > self.env else self.env * self.decay + pk * (1 - self.decay)
            self.gain = min(self.max_gain, self.target / max(self.env, 1e-9))
            gains[i + 1] = self.gain
        pos = np.arange(len(x)) / self.n
        g = np.interp(pos, np.arange(nb + 1), gains)
        if x.ndim == 2:                                    # stereo: one gain for both channels
            g = g[:, None]
        return (x * g).astype(np.float32)


class Demod:
    def __init__(self, fs: int):
        self.fs = int(fs)
        self.mode = "USB"
        self.bw = 2700
        self.offset = 0.0
        self.level_db = -140.0
        self.squelch_db = -200.0       # below: silence
        self.nb = False                # impulse noise blanker
        self.stereo = True             # WFM: decode stereo when the pilot is there
        self.wfm = None                # WFM: FmStereo (stereo + RDS)
        self._phase = 0.0
        self._lock = threading.RLock()  # the window changes the mode while the DSP thread processes
        self._build()

    # ── configuration ──
    def set(self, offset: float | None = None, mode: str | None = None, bw: int | None = None):
        if offset is not None:
            self.offset = float(offset)
        if (mode is None or mode == self.mode) and (bw is None or int(bw) == self.bw):
            return
        with self._lock:
            if mode is not None:
                self.mode = mode
            if bw is not None:
                self.bw = int(bw)
            self._build()

    def set_stereo(self, on: bool):
        self.stereo = bool(on)
        if self.wfm is not None:
            self.wfm.allow_stereo = self.stereo

    def set_rate(self, fs: int):
        if int(fs) != self.fs:
            with self._lock:
                self.fs = int(fs)
                self._build()

    def _build(self):
        wide = self.mode == "WFM"
        # WFM: a broadcast station with stereo and RDS spans about ±130 kHz (Carson), so work at ≥ 300 kHz
        target = 300_000 if wide else 44_000
        self.dec, stages = plan(self.fs, target)
        # first stage at the full receiver rate: a CIC (3 × boxcar) — cheap, and its nulls fall exactly where
        # the bands that would fold onto the channel lie; the later stages do the sharp filtering
        self.stages = [DecimFIR(d, cic=(i == 0 and len(stages) > 1)) for i, d in enumerate(stages)]
        self._nco = None
        self.if_rate = self.fs / self.dec
        r = self.if_rate
        if self.mode in ("USB", "LSB"):
            lo, hi = SSB_LOW, max(SSB_LOW + 300, self.bw)
            half = (hi - lo) / 2
            centre = (lo + hi) / 2 * (1 if self.mode == "USB" else -1)
            taps = self._taps(half, r)
            n = np.arange(len(taps)) - (len(taps) - 1) / 2
            ch = (taps * np.exp(2j * np.pi * centre / r * n)).astype(np.complex64)
        else:
            ch = self._taps(min(self.bw / 2, r * 0.45), r).astype(np.complex64)
        self.chan = FIR(ch)
        self.agc = AGC(r if self.mode != "WFM" else AUDIO_RATE)
        self.fm_last = np.complex64(1)
        self.carrier = 1 + 0j
        self.dc = 0.0
        self.deemph = 0.0
        self.cw_phase = 0.0
        if self.mode == "WFM":
            from .rds import FmStereo
            self.audio_lp = None
            self.wfm = FmStereo(r, stereo=self.stereo)
            self.res = Resampler(r, AUDIO_RATE)
        else:
            self.wfm = None
            self.audio_lp = None
            self.res = Resampler(r, AUDIO_RATE)

    @staticmethod
    def _taps(cut_hz: float, rate: float) -> np.ndarray:
        trans = max(150.0, cut_hz * 0.25)
        n = int(4 * rate / trans) | 1
        n = int(min(max(n, 31), 1023)) | 1
        return lowpass(n, cut_hz / rate)

    # ── processing ──
    def process(self, iq: np.ndarray) -> np.ndarray:
        with self._lock:
            return self._process(iq)

    def _process(self, iq: np.ndarray) -> np.ndarray:
        x = iq
        if self.nb:
            mag = np.abs(x)
            ref = float(np.median(mag)) * 6 + 1e-9
            x = np.where(mag > ref, 0, x).astype(np.complex64)
        n = len(x)
        if self.offset:
            # oscillator from a table (exp per sample is the most expensive step at high rates)
            w = -2 * np.pi * self.offset / self.fs
            tab = self._nco
            if tab is None or tab[0] != w or len(tab[1]) < n:
                tab = self._nco = (w, np.exp(1j * w * np.arange(max(n, 1 << 16))).astype(np.complex64))
            x = x * tab[1][:n]
            x *= np.complex64(np.exp(1j * self._phase))
            self._phase = float((self._phase + w * n) % (2 * np.pi))
        for st in self.stages:
            x = st.process(x)
        x = self.chan.process(x)
        if len(x) == 0:
            return np.zeros(0, np.float32)
        p = float(np.mean(x.real ** 2 + x.imag ** 2))
        self.level_db = 10 * math.log10(p + 1e-20)
        a = self._demod(x)
        if self.mode == "WFM":
            out = self.agc.process(self.wfm.process(a))       # (n, 2): left, right
        else:
            out = self.res.process(self.agc.process(a))
        if self.level_db < self.squelch_db:
            out = np.zeros_like(out)
        return out

    def _demod(self, x: np.ndarray) -> np.ndarray:
        m, r = self.mode, self.if_rate
        if m in ("USB", "LSB", "DSB"):
            return x.real.astype(np.float32)
        if m == "CW":
            n = len(x)
            w = 2 * np.pi * CW_PITCH / r
            ph = self.cw_phase + w * np.arange(n)
            self.cw_phase = float((self.cw_phase + w * n) % (2 * np.pi))
            return (x * np.exp(1j * ph)).real.astype(np.float32)
        if m == "AM":
            env = np.abs(x).astype(np.float32)
            return self._dc_block(env)
        if m == "SAM":                                      # carrier from a narrow average, then synchronous
            k = max(1, int(r / 60))
            c = np.convolve(np.concatenate(([self.carrier] * (k - 1), x)), np.ones(k) / k, mode="valid")
            self.carrier = complex(c[-1]) if len(c) else self.carrier
            ref = c / (np.abs(c) + 1e-12)
            return self._dc_block((x * np.conj(ref)).real.astype(np.float32))
        # FM / WFM: phase difference
        prev = np.concatenate(([self.fm_last], x[:-1]))
        self.fm_last = x[-1]
        d = np.angle(x * np.conj(prev)).astype(np.float32)
        if m == "WFM":
            return (d * (r / (2 * np.pi * 75_000))).astype(np.float32)     # multiplex, ±1 = ±75 kHz
        a = d * (r / (2 * np.pi * 5_000))
        return self._deemphasis(a, r, 530e-6 * 0.1)

    def _dc_block(self, a: np.ndarray) -> np.ndarray:
        out = np.empty_like(a)
        alpha = 0.999
        # one-pole DC follower per sample would be a Python loop: track it per block instead
        self.dc = alpha ** len(a) * self.dc + (1 - alpha ** len(a)) * float(np.mean(a))
        out[:] = a - self.dc
        return out

    def _deemphasis(self, a: np.ndarray, rate: float, tau: float) -> np.ndarray:
        """One-pole low-pass (de-emphasis) as a short FIR approximation with state."""
        alpha = 1 - math.exp(-1 / (rate * tau))
        k = max(2, int(5 / alpha)) if alpha > 0 else 2
        k = min(k, 400)
        h = alpha * (1 - alpha) ** np.arange(k)
        h /= h.sum()
        if not hasattr(self, "_de_hist") or len(self._de_hist) != k - 1:
            self._de_hist = np.zeros(k - 1, np.float32)
        z = np.concatenate((self._de_hist, a))
        y = np.convolve(z, h, mode="valid").astype(np.float32)
        self._de_hist = z[len(z) - (k - 1):]
        return y


class Spectrum:
    """Averaged power spectrum in dBFS, centre in the middle (fftshift)."""

    def __init__(self, size: int = 4096):
        self.set_size(size)
        self.avg = None
        self.alpha = 0.5

    def set_size(self, size: int):
        self.size = int(size)
        n = np.arange(self.size)
        a = (0.35875, 0.48829, 0.14128, 0.01168)            # Blackman-Harris
        w = (a[0] - a[1] * np.cos(2 * np.pi * n / (self.size - 1)) + a[2] * np.cos(4 * np.pi * n / (self.size - 1))
             - a[3] * np.cos(6 * np.pi * n / (self.size - 1)))
        self.win = w.astype(np.float32)
        self.norm = float(np.sum(self.win)) ** 2
        self.avg = None

    def line(self, x: np.ndarray) -> np.ndarray | None:
        if len(x) < self.size:
            return None
        seg = x[-self.size:] * self.win
        p = np.abs(np.fft.fftshift(np.fft.fft(seg))) ** 2 / self.norm
        db = (10 * np.log10(p + 1e-20)).astype(np.float32)
        if self.avg is None or len(self.avg) != len(db):
            self.avg = db
        else:
            self.avg = self.avg * (1 - self.alpha) + db * self.alpha
        return self.avg
