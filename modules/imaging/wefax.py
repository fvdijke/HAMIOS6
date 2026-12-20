"""
WEFAX: HF radiofax, weather charts from DWD Pinneberg (3855, 7880 kHz …), Northwood (4610, 8040 kHz …)
and other meteo services. Tune USB 1.9 kHz below the published carrier frequency.

The picture is an FM tone: 1500 Hz = black … 2300 Hz = white (1900 Hz centre). A chart:

    start tone  5 s   black/white at 300 Hz (IOC 576) or 675 Hz (IOC 288): picks the IOC
    phasing    30 s   black lines with a short white pulse at the line start: where lines begin
    picture           lines at 60/90/120/180/240 per minute (120 is the standard)
    stop tone   5 s   black/white at 450 Hz
    black      10 s

Pixels per line = π × IOC (1810 at IOC 576, 905 at IOC 288). The decoder recognises the tones,
finds the line start and the exact line length in the phasing lines (a straight line through the
white pulses: that also corrects the sound card clock), then reads the picture until the stop tone.
Tuned in halfway (no start tone): lines from the start of the audio at the nominal speed, and the
caller can give the line start.

    decode(samples, rate, lpm=None) -> Chart or None
    Stream(rate, forced=False)      -> feed(block); poll() -> Chart so far (or None); status() -> dict
    signal_status(track, rate)      -> what the signal looks like now (fax-like, black/white Hz, rhythm, tones)
    encode(gray, lpm, ioc)          -> samples at 12 000/s (tests)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .common import WORK_RATE, BlockResampler, TrackBuilder, fit_line, fm_signal, fm_track, freq_to_level, resample, smooth

BLACK_HZ, WHITE_HZ = 1500.0, 2300.0
LPM_CHOICES = (120, 60, 90, 180, 240)
START_HZ = {576: 300.0, 288: 675.0}
STOP_HZ = 450.0
PULSE = 0.05                     # phasing: white pulse, share of the line


def pixels(ioc: int) -> int:
    return int(round(np.pi * ioc))


@dataclass
class Chart:
    gray: np.ndarray             # (lines, pixels) uint8
    lpm: int
    ioc: int
    lines: int
    start_s: float               # where the picture lines start in the audio
    slant_ppm: float = 0.0
    phased: bool = False         # line start from the phasing lines (else: guessed)
    stopped: bool = False        # stop tone heard: chart complete


def _tones(lvl: np.ndarray, rate: int, win_s: float = 0.5):
    """Per window of 0.5 s: the strongest black/white modulation frequency and how clearly it
    stands out ([(start sample, Hz, strength 0..1)]). A start/stop tone is a square wave, so
    nearly all its power sits at one frequency."""
    n = int(win_s * rate)
    out = []
    freqs = np.fft.rfftfreq(n, 1 / rate)
    band = (freqs > 150) & (freqs < 1000)
    w = np.hanning(n)
    for a in range(0, len(lvl) - n + 1, n // 2):
        x = lvl[a:a + n] - lvl[a:a + n].mean()
        p = np.abs(np.fft.rfft(x * w)) ** 2
        tot = p[1:].sum() + 1e-12
        k = int(np.argmax(np.where(band, p, 0)))
        strength = p[max(0, k - 2):k + 3].sum() / tot
        out.append((a, float(freqs[k]), float(strength)))
    return out


def _find_tone(tones, hz: float, after: int = 0, min_s: float = 2.0, win_s: float = 0.5):
    """(start, end) samples of the first stretch of at least min_s with modulation at ~hz."""
    run = []
    need = int(min_s / (win_s / 2))
    for a, f, s in tones:
        if a < after:
            continue
        if abs(f - hz) < 25 and s > 0.35:
            run.append(a)
        else:
            if len(run) >= need:
                return run[0], run[-1] + int(win_s * WORK_RATE)
            run = []
    if len(run) >= need:
        return run[0], run[-1] + int(win_s * WORK_RATE)
    return None


def _phasing(lvl: np.ndarray, rate: int, start: int, lpm: int, max_s: float = 35.0):
    """Phasing lines from `start`: (line start sample a, line length b, number of lines, score)
    or None. Per line the white pulse is found by correlation; a straight line through the
    pulse positions gives the line start and the true line length."""
    L = 60.0 / lpm * rate
    pw = max(2, int(PULSE * L))
    box = smooth(lvl, pw)                           # centred: 1 in the middle of a white pulse
    pos, lines = [], int(max_s * rate / L)
    first = None
    for i in range(lines):
        lo, hi = int(start + i * L), int(start + (i + 1) * L)
        if hi >= len(box):
            break
        seg = box[lo:hi]
        k = int(np.argmax(seg))
        rest = np.delete(seg, slice(max(0, k - pw), k + pw))
        score = seg[k] - (np.median(rest) if len(rest) else 1)
        # a phasing line is black apart from the pulse; a chart line with white on the left is not
        if score > 0.5 and (np.mean(rest) if len(rest) else 1) < 0.2:
            c = lo + k - pw / 2                       # pulse start
            if first is None:
                first = c
            # same place in the line as the first pulse (allow wrapping around the line)
            ph = (c - first) % L
            if ph > L / 2:
                ph -= L
            pos.append((i, first + ph + i * L))
        elif pos and i - pos[-1][0] > 3:
            break                                     # phasing over: picture started
    if len(pos) < 8:
        return None
    idx = np.array([p[0] for p in pos], float)
    y = np.array([p[1] for p in pos])
    a, b = fit_line(idx, y)
    if abs(b / L - 1) >= 0.01:
        return None                                   # pulses do not repeat at this line speed
    on_line = np.abs(y - (a + b * idx)) < 0.01 * L   # pulses where this line speed puts them
    if on_line.sum() < 8:
        return None
    last = int(idx[on_line].max())
    return a, b, last + 1, on_line.sum() / (last + 1)


def line_rhythm(lvl: np.ndarray, rate: int, max_s: float = 20.0) -> tuple[int | None, float]:
    """(lines per minute, how clearly 0..1) from how much the signal repeats itself after one line:
    a chart line looks like the line before it. The shortest line time that repeats nearly as well
    as the best (a line also repeats after two lines). (None, 0) when nothing repeats."""
    x = np.asarray(lvl[-int(max_s * rate):], float)
    if len(x) < 4 * rate:
        return None, 0.0
    step = max(1, rate // 2000)                       # 2000/s is plenty for the rhythm
    x = smooth(x, 4 * step)[::step]                   # FM noise is per sample: average it out first
    r = rate / step
    x = x - smooth(x, int(r))                         # no slow parts: a long black or white stretch is no rhythm
    den = float(np.dot(x, x)) + 1e-12
    score = {}
    for l in LPM_CHOICES:
        L = 60.0 / l * r
        best = 0.0
        for d in range(-3, 4):                        # the sound card clock is never exact
            k = int(round(L)) + d
            if 0 < k < len(x) // 2:
                best = max(best, float(np.dot(x[:-k], x[k:])) / den)
        score[l] = best
    top = max(score.values())
    if top < 0.25:
        return None, max(0.0, top)
    lpm = min((l for l in score if score[l] >= 0.85 * top), key=lambda l: 60.0 / l)
    return lpm, min(1.0, top)


def line_length(lvl: np.ndarray, first: int, b: float, max_lines: int = 160, cols: int = 900) -> float:
    """The true line length (samples) near b: the sound card clock and the transmitter never run
    exactly alike, which makes the chart slant. Of the line lengths within ±1000 ppm the one that
    stands the picture straight: then vertical things (the frame, grid lines, coasts) line up from
    line to line and the column averages are at their sharpest; slanting isobars average out at any
    length. b itself when nothing stands out (all white, noise)."""
    n = int((len(lvl) - first) // (b * 1.002)) - 1
    if n < 12:
        return b
    tr = smooth(lvl, max(1, int(b / cols)))
    rows = np.unique(np.linspace(0, n - 1, min(n, max_lines)).astype(int)).astype(float)   # whole lines only
    cx = (np.arange(cols) + 0.5) / cols

    def score(bb):
        pos = first + rows[:, None] * bb + cx[None, :] * bb
        m = np.interp(pos, np.arange(len(tr)), tr).mean(axis=0)
        return float(np.var(m))

    grid = b * (1 + np.arange(-1000, 1001, 50) * 1e-6)
    sc = np.array([score(bb) for bb in grid])
    k = int(np.argmax(sc))
    if sc[k] < 1.3 * float(np.median(sc)) + 1e-9:
        return b                                       # no vertical structure to go by
    fine = grid[k] * (1 + np.arange(-50, 51, 5) * 1e-6)
    return float(fine[int(np.argmax([score(bb) for bb in fine]))])


def signal_status(f: np.ndarray, rate: int, win_s: float = 10.0) -> dict:
    """What the last win_s of audio looks like, for the status card and the waterfall:
    fax  0..1      how much it looks like a fax signal (FM between black and white)
    black, white   Hz where black and white sit (None when no fax signal)
    offset         Hz the signal sits off from 1500/2300 (tuning)
    lpm, rhythm    line speed the signal repeats at, and how clearly
    tone           "start" / "stop" / "" — a start or stop tone right now"""
    out = {"fax": 0.0, "black": None, "white": None, "offset": None, "lpm": None, "rhythm": 0.0, "tone": ""}
    x = np.asarray(f[-int(win_s * rate):], float)
    if len(x) < 2 * rate:
        return out
    xs = smooth(x, max(1, rate // 1000))
    share = float(np.mean((xs > BLACK_HZ - 100) & (xs < WHITE_HZ + 100)))
    out["fax"] = float(np.clip((share - 0.7) / 0.25, 0.0, 1.0))   # noise: ~0.6, fax: ~1
    if out["fax"] > 0.3:
        hist, edges = np.histogram(xs, bins=np.arange(1300, 2560, 10))
        mid = (edges[:-1] + edges[1:]) / 2
        wz = (mid > 2150) & (mid < 2500)
        bz = (mid > 1350) & (mid < 1700)
        white = float(mid[wz][np.argmax(hist[wz])]) if hist[wz].max() > 0 else None
        black = float(mid[bz][np.argmax(hist[bz])]) if hist[bz].max() > 0 else None
        out["white"], out["black"] = white, black
        # tuning: from white (most of a chart), else from black
        if white is not None and hist[wz].max() > 0.02 * len(xs):
            out["offset"] = white - WHITE_HZ
        elif black is not None and hist[bz].max() > 0.02 * len(xs):
            out["offset"] = black - BLACK_HZ
    lvl = freq_to_level(x, BLACK_HZ, WHITE_HZ)
    out["lpm"], out["rhythm"] = line_rhythm(lvl, rate)
    tail = lvl[-int(3 * rate):]
    for a, hz, st in _tones(tail, rate)[-2:]:
        if st > 0.35:
            if any(abs(hz - h) < 25 for h in START_HZ.values()):
                out["tone"] = "start"
            elif abs(hz - STOP_HZ) < 25:
                out["tone"] = "stop"
    return out


def decode_track(f: np.ndarray, rate: int, lpm: int | None = None, ioc: int | None = None,
                 line_start_s: float | None = None, forced: bool = False) -> Chart | None:
    """forced: the user pressed Start — decode from line_start_s (or the start of the track) without a
    start tone; the line speed (if not given) from the rhythm of the lines, the true line length from
    how the picture drifts from one line to the next."""
    lvl = freq_to_level(f, BLACK_HZ, WHITE_HZ)
    tones = _tones(lvl, rate)
    start = None
    for io, hz in START_HZ.items():
        if ioc is not None and io != ioc:
            continue
        st = _find_tone(tones, hz)
        if st and (start is None or st[0] < start[0]):
            start, ioc_found = st, io
    if start is not None:
        ioc = ioc_found
    ioc = ioc or 576
    after = start[1] if start else 0
    # line speed: the one whose phasing lines line up best
    best = None
    for l in ([lpm] if lpm else LPM_CHOICES):
        ph = _phasing(lvl, rate, after, l)
        if ph and (best is None or ph[3] > best[1][3] + 0.05):
            best = (l, ph)
    stop = _find_tone(tones, STOP_HZ, after=after)
    npx = pixels(ioc)
    if best:
        lpm, (a, b, n_ph, _q) = best
        first = a + n_ph * b                          # first picture line
        phased = True
    else:
        if start is None and line_start_s is None and lpm is None and not forced:
            return None                               # nothing that looks like a chart
        first = (line_start_s * rate) if line_start_s is not None else after
        if not lpm and forced:
            lpm = line_rhythm(lvl[int(first):int(first) + 20 * rate], rate)[0]
        lpm = lpm or 120
        b = 60.0 / lpm * rate
        if forced or start is None:
            b = line_length(lvl[:stop[0] if stop else len(lvl)], int(first), b)
        phased = False
    end = stop[0] if stop else len(lvl)
    n = int(max(0, (end - first) // b))
    tr = smooth(lvl, max(1, int(round(b / npx))))
    if n:
        pos = first + np.arange(n)[:, None] * b + (np.arange(npx)[None, :] + 0.5) * b / npx
        gray = (255 * np.interp(pos, np.arange(len(tr)), tr)).astype(np.uint8)
    else:
        gray = np.zeros((0, npx), np.uint8)
    L = 60.0 / lpm * rate
    return Chart(gray, lpm, ioc, n, first / rate, (L / b - 1) * 1e6, phased, stop is not None)


def decode(samples: np.ndarray, rate: int, lpm: int | None = None, ioc: int | None = None,
           line_start_s: float | None = None) -> Chart | None:
    x = resample(samples, rate)
    f = fm_track(x, WORK_RATE, lo=1100, hi=2700, smooth_n=2)
    return decode_track(f, WORK_RATE, lpm, ioc, line_start_s)


class Stream:
    """Live: audio blocks in, the chart as it grows out (from the start tone on)."""

    def __init__(self, rate: int, lpm: int | None = None, forced: bool = False):
        self._rs = BlockResampler(rate)
        self._tb = TrackBuilder("fm", WORK_RATE, lo=1100, hi=2700, smooth_n=2)
        self.lpm = lpm
        self.forced = forced              # Start pressed: decode from the first audio, no start tone needed
        self._lpm_found: int | None = None  # forced: the line speed once the rhythm is clear (then kept)

    def feed(self, block: np.ndarray):
        self._tb.feed(self._rs.feed(block))

    def flush(self):
        """End of the audio (recording finished, receiver stopped): process what is still held back."""
        self._tb.feed(np.zeros(0), final=True)

    def poll(self) -> Chart | None:
        tr = self._tb.track
        if self.forced:
            if len(tr) < 2 * WORK_RATE:                 # lines from the first seconds on
                return None
            lpm = self.lpm or self._lpm_found
            if lpm is None and len(tr) >= 8 * WORK_RATE:
                found, clear = line_rhythm(freq_to_level(tr[:20 * WORK_RATE], BLACK_HZ, WHITE_HZ), WORK_RATE)
                if found and clear >= 0.35:
                    self._lpm_found = lpm = found       # keep it: the picture must not jump about
            return decode_track(tr, WORK_RATE, lpm or 120, line_start_s=0.0, forced=True)
        if len(tr) < 8 * WORK_RATE:
            return None
        return decode_track(self._tb.track, WORK_RATE, self.lpm)

    def status(self) -> dict:
        return signal_status(self._tb.track, WORK_RATE)


# ── encoder (tests) ──────────────────────────────────────────────────────────
def encode(gray: np.ndarray, lpm: int = 120, ioc: int = 576, rate: int = WORK_RATE,
           clock_ppm: float = 0.0, phasing_s: float = 30.0) -> np.ndarray:
    """A complete WEFAX transmission of a grayscale picture (columns resized to π·IOC)."""
    npx = pixels(ioc)
    gray = np.asarray(gray, float)
    xx = (np.arange(npx) * gray.shape[1] / npx).astype(int)
    img = gray[:, xx]
    k = 1.0 / (1 + clock_ppm * 1e-6)
    L = 60.0 / lpm * k

    def square(hz, secs):
        t = np.arange(int(secs * k * rate)) / rate
        return np.where((t * hz * 2).astype(int) % 2 == 0, WHITE_HZ, BLACK_HZ)

    def lines(rows):
        n = int(round(len(rows) * L * rate))
        t = np.arange(n) / rate
        li = np.minimum((t / L).astype(int), len(rows) - 1)
        px = np.minimum(((t / L - li) * npx).astype(int), npx - 1)
        return BLACK_HZ + rows[li, px] / 255 * (WHITE_HZ - BLACK_HZ)

    n_ph = int(phasing_s / (60.0 / lpm))
    ph_row = np.zeros(npx)
    ph_row[: int(PULSE * npx)] = 255
    fr = np.concatenate([
        np.full(int(2.0 * rate), BLACK_HZ),
        square(START_HZ[ioc], 5.0),
        lines(np.tile(ph_row, (n_ph, 1))),
        lines(img),
        square(STOP_HZ, 5.0),
        np.full(int(10.0 * k * rate), BLACK_HZ),
    ])
    return 0.5 * fm_signal(fr, rate)
