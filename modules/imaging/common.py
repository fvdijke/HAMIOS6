"""Shared signal processing for the picture modes: band-pass, FM and AM demodulation, timing."""

from __future__ import annotations

import numpy as np

WORK_RATE = 12_000            # all picture decoders work at this rate (as the digi decoders)


def to_mono(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 2:
        x = x.mean(axis=1)
    return x


def resample(x: np.ndarray, rate: int, out_rate: int = WORK_RATE) -> np.ndarray:
    """Any rate -> out_rate (FFT low-pass before down-sampling, linear interpolation)."""
    x = to_mono(x)
    if rate == out_rate or len(x) == 0:
        return x
    if rate > out_rate:
        x = bandpass(x, rate, 0.0, 0.45 * out_rate)
    n_out = int(len(x) * out_rate / rate)
    return np.interp(np.arange(n_out) * rate / out_rate, np.arange(len(x)), x)


def bandpass(x: np.ndarray, rate: int, lo: float, hi: float) -> np.ndarray:
    """Zero-phase FFT band-pass with soft (raised-cosine) edges."""
    n = len(x)
    if n == 0:
        return x
    nf = 1 << int(np.ceil(np.log2(n)))
    X = np.fft.rfft(x, nf)
    f = np.fft.rfftfreq(nf, 1 / rate)
    edge = 100.0
    g = np.ones_like(f)
    if lo > 0:
        g *= np.clip((f - (lo - edge)) / edge, 0, 1)
    g *= np.clip(((hi + edge) - f) / edge, 0, 1)
    g = 0.5 - 0.5 * np.cos(np.pi * g)
    return np.fft.irfft(X * g, nf)[:n]


def analytic(x: np.ndarray) -> np.ndarray:
    """Analytic signal (Hilbert transform via the FFT)."""
    n = len(x)
    nf = 1 << int(np.ceil(np.log2(max(n, 2))))
    X = np.fft.fft(x, nf)
    h = np.zeros(nf)
    h[0] = 1
    h[1:nf // 2] = 2
    h[nf // 2] = 1
    return np.fft.ifft(X * h)[:n]


def smooth(x: np.ndarray, n: int) -> np.ndarray:
    n = max(1, int(n))
    if n == 1:
        return x
    k = np.ones(n) / n
    return np.convolve(x, k, mode="same")


def fm_track(x: np.ndarray, rate: int, lo: float = 1000.0, hi: float = 2500.0,
             smooth_n: int = 3) -> np.ndarray:
    """Instantaneous frequency (Hz) per sample of a tone between lo and hi (SSTV, WEFAX)."""
    z = analytic(bandpass(x, rate, lo, hi))
    d = z[1:] * np.conj(z[:-1])
    f = np.angle(d) * rate / (2 * np.pi)
    f = np.concatenate([f[:1], f])
    # weak samples (between words, noise) say little about the frequency: weigh by amplitude
    a = np.abs(z)
    w = smooth(a, smooth_n) + 1e-12
    return smooth(f * a, smooth_n) / w


def am_envelope(x: np.ndarray, rate: int, carrier: float, bw: float) -> np.ndarray:
    """Envelope of an AM tone."""
    return np.abs(analytic(bandpass(x, rate, carrier - bw, carrier + bw)))


def freq_to_level(f: np.ndarray, black: float = 1500.0, white: float = 2300.0) -> np.ndarray:
    """Tone frequency -> 0 (black) .. 1 (white)."""
    return np.clip((f - black) / (white - black), 0.0, 1.0)


def sample_at(track: np.ndarray, t: np.ndarray, rate: int) -> np.ndarray:
    """Values of a per-sample track at times t (s), linear interpolation."""
    return np.interp(np.asarray(t) * rate, np.arange(len(track)), track, left=np.nan, right=np.nan)


def tone(freqs_durs, rate: int, phase: float = 0.0) -> tuple[np.ndarray, float]:
    """Phase-continuous tone sequence [(Hz, s), ...] -> samples (encoders)."""
    out = []
    carry = 0.0                      # fractional samples, so long sequences keep their timing
    for f, d in freqs_durs:
        exact = d * rate + carry
        n = int(round(exact))
        carry = exact - n
        if n <= 0:
            continue
        ph = phase + 2 * np.pi * np.cumsum(np.full(n, f / rate))
        out.append(np.sin(ph))
        phase = ph[-1]
    return (np.concatenate(out) if out else np.zeros(0)), phase


def fm_signal(freq_per_sample: np.ndarray, rate: int, phase: float = 0.0) -> np.ndarray:
    """A tone that follows a frequency track (encoders: pixels as frequencies)."""
    return np.sin(phase + 2 * np.pi * np.cumsum(freq_per_sample) / rate)


def fit_line(idx: np.ndarray, pos: np.ndarray, keep: float = 0.7) -> tuple[float, float]:
    """Robust straight line pos ≈ a + b·idx: least squares, then again on the best `keep` part.
    Used for the line starts: the slope absorbs a sound card that runs a little fast or slow."""
    idx = np.asarray(idx, float)
    pos = np.asarray(pos, float)
    if len(idx) == 0:
        return 0.0, 0.0
    if len(idx) == 1:
        return float(pos[0]), 0.0
    b, a = np.polyfit(idx, pos, 1)
    for _ in range(2):
        r = np.abs(pos - (a + b * idx))
        good = r <= np.quantile(r, keep) + 1e-9
        if good.sum() >= 2:
            b, a = np.polyfit(idx[good], pos[good], 1)
    return float(a), float(b)


def psnr(a: np.ndarray, b: np.ndarray) -> float:
    """Peak signal-to-noise ratio (dB) of two pictures in 0..255 (tests)."""
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    mse = np.nanmean((a - b) ** 2)
    return float("inf") if mse == 0 else float(10 * np.log10(255 ** 2 / mse))


def add_noise(x: np.ndarray, snr_db: float, rng=None) -> np.ndarray:
    """White noise at the given SNR over the whole audio band (tests)."""
    rng = rng or np.random.default_rng(1)
    p = np.mean(x ** 2)
    return x + rng.normal(0, np.sqrt(p / 10 ** (snr_db / 10)), len(x))


class BlockResampler:
    """Sound-card blocks at any rate -> WORK_RATE, without seams between blocks: a short
    low-pass FIR with history, then linear interpolation on a running clock."""

    def __init__(self, rate: int, out_rate: int = WORK_RATE):
        self.rate, self.out = int(rate), int(out_rate)
        self._t = 0.0                            # next output time, in input samples
        self._hist = np.zeros(0)
        self._base = 0                           # input index of _hist[0]
        if self.rate > self.out:
            n = np.arange(63) - 31
            c = 0.45 * self.out / self.rate
            h = 2 * c * np.sinc(2 * c * n) * np.hamming(63)
            self._fir = h / h.sum()
        else:
            self._fir = None
        self._fir_tail = np.zeros(0)

    def feed(self, x: np.ndarray) -> np.ndarray:
        x = to_mono(x)
        if self.rate == self.out:
            return x
        if self._fir is not None:                # causal FIR with carried history (31 samples late)
            buf = np.concatenate([self._fir_tail, x])
            y = np.convolve(buf, self._fir, mode="valid") if len(buf) >= len(self._fir) else np.zeros(0)
            self._fir_tail = buf[-(len(self._fir) - 1):]
            x = y
        self._hist = np.concatenate([self._hist, x])
        end = self._base + len(self._hist) - 1   # last input index we can interpolate up to
        step = self.rate / self.out
        if self._t > end:
            return np.zeros(0)
        n = int((end - self._t) // step) + 1
        ts = self._t + step * np.arange(n)
        y = np.interp(ts - self._base, np.arange(len(self._hist)), self._hist)
        self._t = ts[-1] + step
        keep = int(self._t) - self._base - 1     # drop input we no longer need
        if keep > 0:
            self._hist = self._hist[keep:]
            self._base += keep
        return y


class TrackBuilder:
    """Running FM track (Hz per sample) or AM envelope of audio that keeps coming in.
    Works in chunks with overlap, so the FFT-based filters see no edges in the result."""

    CHUNK_S, MARGIN_S = 2.0, 0.25

    def __init__(self, kind: str = "fm", rate: int = WORK_RATE, **kw):
        self.kind, self.rate, self.kw = kind, rate, kw
        self.audio = np.zeros(0)
        self.track = np.zeros(0)

    def _make(self, x: np.ndarray) -> np.ndarray:
        if self.kind == "fm":
            return fm_track(x, self.rate, **self.kw)
        return am_envelope(x, self.rate, **self.kw)

    def feed(self, x: np.ndarray, final: bool = False) -> np.ndarray:
        """Add audio (at self.rate); returns the new part of the track."""
        self.audio = np.concatenate([self.audio, x])
        chunk, margin = int(self.CHUNK_S * self.rate), int(self.MARGIN_S * self.rate)
        new = []
        while True:
            p = len(self.track)
            have = len(self.audio) - p
            if have >= chunk + margin:
                seg = self.audio[max(0, p - margin): p + chunk + margin]
                tr = self._make(seg)
                off = p - max(0, p - margin)
                part = tr[off: off + chunk]
            elif final and have > 0:
                seg = self.audio[max(0, p - margin):]
                tr = self._make(seg)
                part = tr[p - max(0, p - margin):]
            else:
                break
            self.track = np.concatenate([self.track, part])
            new.append(part)
            if final and have <= chunk + margin:
                break
        return np.concatenate(new) if new else np.zeros(0)
