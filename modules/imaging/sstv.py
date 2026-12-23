"""
SSTV: slow-scan television, the picture mode on HF (14.230, 7.171, 3.735 MHz …) and from the ISS.

The picture is a tone: 1200 Hz = sync, 1500 Hz = black … 2300 Hz = white. A transmission starts
with the VIS code (calibration header + 7-bit mode number), then the lines follow.

Every mode is a list of segments for one line (or two lines, for Robot 36 and PD): sync pulses,
porches and colour scans. The encoder and the decoder read the same list, so they cannot drift
apart. The decoder finds every sync pulse, fits a straight line through them (that also corrects a
sound card that runs a little fast or slow, the 'slant') and reads the pixels from the frequency.

    decode(samples, rate)  -> Picture or None (no VIS code)
    Stream(rate)           -> feed(block); poll() -> Picture so far (or None); status() -> dict
    signal_status(track, rate) -> what the signal looks like now (sync, tones, tuning, mode rhythm)
    encode(rgb, mode)      -> samples at 12 000/s (tests)
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .common import (WORK_RATE, BlockResampler, TrackBuilder, fit_line, fm_signal, fm_track,
                     freq_to_level, resample, smooth)

SYNC_HZ, BLACK_HZ, WHITE_HZ, LEADER_HZ = 1200.0, 1500.0, 2300.0, 1900.0
VIS_BIT_S = 0.030


@dataclass(frozen=True)
class Mode:
    name: str
    vis: int
    width: int
    height: int
    color: str                    # "rgb" (Martin, Scottie) or "yuv" (Robot, PD)
    segments: tuple               # one group: ("sync", s) | ("porch", s, Hz) | ("scan", s, channel)
    lines_per_group: int = 1
    lead: tuple = ()              # once, before the first line (Scottie: a sync pulse)

    @property
    def group_s(self) -> float:
        return sum(seg[1] for seg in self.segments)

    def offsets(self) -> list[tuple[float, tuple]]:
        t, out = 0.0, []
        for seg in self.segments:
            out.append((t, seg))
            t += seg[1]
        return out

    @property
    def sync_offset(self) -> float:
        return next(o for o, s in self.offsets() if s[0] == "sync")

    @property
    def sync_s(self) -> float:
        return next(s[1] for s in self.segments if s[0] == "sync")

    @property
    def seconds(self) -> float:
        return sum(s[1] for s in self.lead) + self.group_s * self.height / self.lines_per_group


def _martin(name, vis, scan):
    p = 0.000572
    return Mode(name, vis, 320, 256, "rgb", (("sync", 0.004862), ("porch", p, BLACK_HZ),
                ("scan", scan, "G"), ("porch", p, BLACK_HZ), ("scan", scan, "B"), ("porch", p, BLACK_HZ),
                ("scan", scan, "R"), ("porch", p, BLACK_HZ)))


def _scottie(name, vis, scan):
    p = 0.0015
    return Mode(name, vis, 320, 256, "rgb", (("porch", p, BLACK_HZ), ("scan", scan, "G"),
                ("porch", p, BLACK_HZ), ("scan", scan, "B"), ("sync", 0.009), ("porch", p, BLACK_HZ),
                ("scan", scan, "R")), lead=(("sync", 0.009),))


def _pd(name, vis, w, h, scan):
    return Mode(name, vis, w, h, "yuv", (("sync", 0.020), ("porch", 0.00208, BLACK_HZ),
                ("scan", scan, "Y0"), ("scan", scan, "RY"), ("scan", scan, "BY"), ("scan", scan, "Y1")),
                lines_per_group=2)


MODES = {m.name: m for m in (
    _martin("Martin M1", 44, 0.146432),
    _martin("Martin M2", 40, 0.073216),
    _scottie("Scottie S1", 60, 0.138240),
    _scottie("Scottie S2", 56, 0.088064),
    _scottie("Scottie DX", 76, 0.345600),
    Mode("Robot 36", 8, 320, 240, "yuv", (
        ("sync", 0.009), ("porch", 0.003, BLACK_HZ), ("scan", 0.088, "Y0"),
        ("porch", 0.0045, BLACK_HZ), ("porch", 0.0015, LEADER_HZ), ("scan", 0.044, "RY"),
        ("sync", 0.009), ("porch", 0.003, BLACK_HZ), ("scan", 0.088, "Y1"),
        ("porch", 0.0045, WHITE_HZ), ("porch", 0.0015, LEADER_HZ), ("scan", 0.044, "BY")),
        lines_per_group=2),
    Mode("Robot 72", 12, 320, 240, "yuv", (
        ("sync", 0.009), ("porch", 0.003, BLACK_HZ), ("scan", 0.138, "Y0"),
        ("porch", 0.0045, BLACK_HZ), ("porch", 0.0015, LEADER_HZ), ("scan", 0.069, "RY"),
        ("porch", 0.0045, WHITE_HZ), ("porch", 0.0015, LEADER_HZ), ("scan", 0.069, "BY"))),
    _pd("PD 90", 99, 320, 256, 0.170240),
    _pd("PD 120", 95, 640, 496, 0.121600),
    _pd("PD 180", 96, 640, 496, 0.183040),
)}
BY_VIS = {m.vis: m for m in MODES.values()}


# ── colour ───────────────────────────────────────────────────────────────────
def rgb_to_ycc(rgb: np.ndarray) -> np.ndarray:
    """Full-range BT.601 (as the encoders of most SSTV programs): Y, Cr (R-Y), Cb (B-Y) in 0..255."""
    r, g, b = [rgb[..., i].astype(float) for i in range(3)]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    return np.stack([y, 128 + 0.713 * (r - y), 128 + 0.564 * (b - y)], axis=-1)


def ycc_to_rgb(y, cr, cb) -> np.ndarray:
    r = y + 1.402 * (cr - 128)
    b = y + 1.772 * (cb - 128)
    g = (y - 0.299 * r - 0.114 * b) / 0.587
    return np.clip(np.stack([r, g, b], axis=-1), 0, 255)


# ── VIS code ─────────────────────────────────────────────────────────────────
def find_vis(f: np.ndarray, rate: int, start: int = 0):
    """First VIS code in the frequency track from `start`: (mode, sample where the picture
    starts) or None. The header: 1900 Hz leader, 1200 Hz start bit, 7 data bits LSB first
    (1100 Hz = 1, 1300 Hz = 0), even parity, 1200 Hz stop bit."""
    bit = int(VIS_BIT_S * rate)
    lead = int(0.200 * rate)
    if len(f) - start < lead + 10 * bit:
        return None
    m_bit = smooth(f, int(0.020 * rate))            # 20 ms mean, centred
    m_lead = smooth(f, lead)
    # start bit centred at s+bit/2, leader centred at s-lead/2-5 ms
    s = np.arange(max(start, lead + bit), len(f) - 10 * bit)
    ok = (np.abs(m_bit[s + bit // 2] - SYNC_HZ) < 70) & \
         (np.abs(m_lead[s - lead // 2 - int(0.005 * rate)] - LEADER_HZ) < 70)
    cand = s[ok]
    tried_until = -1
    for c in cand:
        if c <= tried_until:
            continue
        tried_until = c + bit                       # one try per start bit
        lo = max(0, c - bit // 2)                   # exact edge: last sample above 1550 Hz
        win = f[lo: c + bit // 2]
        above = np.nonzero(win > (LEADER_HZ + SYNC_HZ) / 2)[0]
        s0 = lo + (above[-1] + 1 if len(above) else bit // 2)
        bits = []
        for i in range(1, 9):
            a = s0 + i * bit + bit // 5
            v = float(np.median(f[a: s0 + (i + 1) * bit - bit // 5]))
            if not 1020 < v < 1380:
                bits = None
                break
            bits.append(1 if v < SYNC_HZ else 0)
        if not bits:
            continue
        stop = float(np.median(f[s0 + 9 * bit + bit // 5: s0 + 10 * bit - bit // 5]))
        if abs(stop - SYNC_HZ) > 80 or sum(bits) % 2:
            continue
        code = sum(b << i for i, b in enumerate(bits[:7]))
        mode = BY_VIS.get(code)
        if mode is not None:
            return mode, s0 + 10 * bit
    return None


# ── what the signal looks like (status card, waterfall) ──────────────────────
def _peak(xs: np.ndarray, lo: float, hi: float, min_share: float = 0.01) -> float | None:
    """Hz of the most common value of xs between lo and hi, None when too little lies there."""
    sel = xs[(xs > lo) & (xs < hi)]
    if len(sel) < min_share * len(xs):
        return None
    hist, edges = np.histogram(sel, bins=np.arange(lo, hi + 10, 10))
    k = int(np.argmax(hist))
    return float((edges[k] + edges[k + 1]) / 2)


def mode_rhythm(f: np.ndarray, rate: int, max_s: float = 8.0) -> tuple[Mode | None, float]:
    """The mode whose sync pulses repeat at the rhythm of the signal, and how clearly (0..1):
    how much the 'sync now' pattern looks like itself one sync period later. (None, score)
    when nothing repeats."""
    x = np.asarray(f[-int(max_s * rate):], float)
    if len(x) < 2 * rate:
        return None, 0.0
    step = max(1, rate // 2000)
    xs = smooth(x, max(1, int(0.002 * rate)))[::step]
    r = rate / step
    sync = (np.abs(xs - SYNC_HZ) < 80).astype(float)
    sync -= sync.mean()
    den = float(np.dot(sync, sync)) + 1e-12
    best, top = None, 0.0
    for m in MODES.values():
        n_sync = sum(1 for seg in m.segments if seg[0] == "sync")
        L = m.group_s / n_sync * r
        sc = 0.0
        for d in range(-2, 3):                       # sound card clock
            k = int(round(L)) + d
            if 0 < k < len(sync) // 2:
                sc = max(sc, float(np.dot(sync[:-k], sync[k:])) / den)
        if sc > top + 0.02:
            best, top = m, sc
    if top < 0.25:
        return None, max(0.0, top)
    return best, min(1.0, top)


def signal_status(f: np.ndarray, rate: int, win_s: float = 6.0) -> dict:
    """What the last win_s of audio looks like:
    sstv 0..1       how much it looks like SSTV (sync pulses at a mode's rhythm)
    sync            Hz where the sync pulses actually sit (None when not found)
    black, white    the range the picture tones span (2 % / 98 %), ideally 1500 … 2300 Hz
    offset          Hz the signal sits off (from the sync pulses, else white): the tuning
    mode, rhythm    the mode the rhythm fits, and how clearly
    tone            "header" while the 1900 Hz VIS leader sounds, else """""
    out = {"sstv": 0.0, "sync": None, "black": None, "white": None, "offset": None,
           "mode": None, "rhythm": 0.0, "tone": ""}
    x = np.asarray(f[-int(win_s * rate):], float)
    if len(x) < 2 * rate:
        return out
    xs = smooth(x, max(1, int(0.002 * rate)))
    m, rh = mode_rhythm(x, rate)
    out["mode"], out["rhythm"] = (m.name if m else None), rh
    out["sstv"] = float(np.clip((rh - 0.15) / 0.45, 0.0, 1.0))
    tail = xs[-int(0.3 * rate):]
    if np.mean(np.abs(tail - LEADER_HZ) < 60) > 0.8:
        out["tone"] = "header"
    if out["tone"]:                                   # the leader is one clean tone: best for tuning
        out["offset"] = float(np.median(tail[np.abs(tail - LEADER_HZ) < 60])) - LEADER_HZ
    if out["sstv"] >= 0.3:
        out["sync"] = _peak(xs, SYNC_HZ - 150, SYNC_HZ + 150, 0.004)   # Martin: 1 % of the time
        pic = xs[(xs > SYNC_HZ + 150) & (xs < WHITE_HZ + 250)]
        if len(pic) > 0.2 * len(xs):                  # the range the picture tones span
            out["black"], out["white"] = (float(v) for v in np.percentile(pic, (2, 98)))
        if out["sync"] is not None and out["offset"] is None:
            out["offset"] = out["sync"] - SYNC_HZ
    return out


# ── picture ──────────────────────────────────────────────────────────────────
@dataclass
class Picture:
    mode: Mode
    rgb: np.ndarray                      # (height, width, 3) uint8; lines not received are black
    lines: int                           # lines received
    slant_ppm: float = 0.0               # how much faster (+) the sender's clock ran than ours
    start_s: float = 0.0                 # where the picture starts in the audio
    sync_found: float = 0.0              # share of sync pulses found (signal quality)
    vis_heard: bool = True               # False: the mode comes from the rhythm (Start pressed)
    closed: bool = False                 # ended before its last line (joined halfway): finished as it is

    @property
    def complete(self) -> bool:
        return self.lines >= self.mode.height


def _find_syncs(f: np.ndarray, rate: int, mode: Mode, t0: int, groups: int):
    """Sync pulse starts per group: [(group, sample)] for the pulses that are clearly there.
    The search follows the pulses found so far (a straight line through them), so a sound card
    that runs fast or slow does not walk out of the search window."""
    T = mode.group_s * rate
    n = max(2, int(mode.sync_s * rate))
    low = smooth((f < (SYNC_HZ + BLACK_HZ) / 2).astype(float), n)   # centred box: 1 inside a sync
    win = int(max(0.004, 0.02 * mode.group_s) * rate)
    a, b = t0 + mode.sync_offset * rate, T                           # predicted pulse start
    out = []
    for g in range(groups):
        exp = a + b * g + n / 2
        lo, hi = int(exp - win), int(exp + win)
        if lo < 0 or hi >= len(low):
            continue
        k = int(np.argmax(low[lo:hi]))
        if low[lo + k] > 0.7:
            # middle of the plateau: robust against edges smeared by noise
            seg = low[lo:hi] > low[lo + k] - 0.08
            idx = np.nonzero(seg)[0]
            run = idx[(idx >= k - n) & (idx <= k + n)]
            out.append((g, lo + (run.min() + run.max()) / 2 - n / 2))
            if len(out) >= 4 and (len(out) < 32 or len(out) % 8 == 0):
                a2, b2 = fit_line([o[0] for o in out], [o[1] for o in out])
                if abs(b2 / T - 1) < 0.01:
                    a, b = a2, b2
    return out


def find_phase(f: np.ndarray, rate: int, mode: Mode) -> int | None:
    """Where a group of lines starts in f (0 <= sample < one group) without a VIS code: the track
    folded over one group, compared with the parts every group has (sync pulses and porches).
    Tells the two halves of a Robot 36 group apart too. None when the signal does not fit."""
    T = mode.group_s * rate
    L, groups = int(round(T)), int(len(f) // T)
    if groups < 2:
        return None
    x = np.clip(smooth(np.asarray(f, float), max(1, int(0.001 * rate))), 1000.0, 2500.0)
    idx = (np.arange(groups)[:, None] * T + np.arange(L)).astype(int)
    prof = np.median(x[np.minimum(idx, len(x) - 1)], axis=0)
    want, known = np.zeros(L), np.zeros(L)
    for off, seg in mode.offsets():
        if seg[0] == "scan":
            continue
        a, z = int(round(off * rate)), int(round((off + seg[1]) * rate))
        want[a:z], known[a:z] = (SYNC_HZ if seg[0] == "sync" else seg[2]), 1.0
    # mean squared difference on the known parts, for every shift at once (circular correlation)
    P, P2 = np.fft.rfft(prof), np.fft.rfft(prof ** 2)
    cost = np.fft.irfft(P2 * np.conj(np.fft.rfft(known)) - 2 * P * np.conj(np.fft.rfft(want)), L)
    cost = (cost + float(np.sum(want ** 2))) / known.sum()
    k = int(np.argmin(cost))
    return k if cost[k] < 250.0 ** 2 else None


def decode_track(f: np.ndarray, rate: int, mode: Mode, t0: int) -> Picture:
    """The picture of a frequency track whose picture data starts at sample t0 (after the VIS)."""
    t0 = t0 + int(round(sum(s[1] for s in mode.lead) * rate))
    T = mode.group_s * rate
    groups_total = mode.height // mode.lines_per_group
    groups = int(min(groups_total, max(0, (len(f) - t0) // T)))
    rgb = np.zeros((mode.height, mode.width, 3), np.uint8)
    if groups <= 0:
        return Picture(mode, rgb, 0, start_s=t0 / rate)
    syncs = _find_syncs(f, rate, mode, t0, groups)
    if len(syncs) >= 3:
        a, b = fit_line([g for g, _ in syncs], [p for _, p in syncs])
        if abs(b / T - 1) > 0.01:                     # more than 1 % off: wrong lock, use the clock
            a, b = t0 + mode.sync_offset * rate, T
    else:
        a, b = t0 + mode.sync_offset * rate, T
    scale = b / T                                     # sender clock vs ours
    start0 = a - mode.sync_offset * rate * scale      # group 0 start
    # a group may only be read when all of it has arrived
    groups = int(min(groups, max(0, (len(f) - start0) // b)))
    lvl = freq_to_level(f)
    chans: dict[str, np.ndarray] = {}
    for off, seg in mode.offsets():
        if seg[0] != "scan":
            continue
        npx = mode.width
        px = seg[1] / npx
        tr = smooth(lvl, max(1, int(round(px * rate * scale))))
        g = np.arange(groups)[:, None]
        k = np.arange(npx)[None, :]
        pos = start0 + g * b + (off + (k + 0.5) * px) * rate * scale
        chans[seg[2]] = 255 * np.interp(pos, np.arange(len(tr)), tr)
    lpg = mode.lines_per_group
    if mode.color == "rgb":
        img = np.stack([chans["R"], chans["G"], chans["B"]], axis=-1)
        rgb[:groups] = np.clip(img, 0, 255).astype(np.uint8)
    elif lpg == 1:
        rgb[:groups] = ycc_to_rgb(chans["Y0"], chans["RY"], chans["BY"]).astype(np.uint8)
    else:
        rgb[0:2 * groups:2] = ycc_to_rgb(chans["Y0"], chans["RY"], chans["BY"]).astype(np.uint8)
        rgb[1:2 * groups:2] = ycc_to_rgb(chans["Y1"], chans["RY"], chans["BY"]).astype(np.uint8)
    return Picture(mode, rgb, groups * lpg, slant_ppm=(1 / scale - 1) * 1e6, start_s=t0 / rate,
                   sync_found=len(syncs) / max(1, groups))


def decode(samples: np.ndarray, rate: int, mode: str | None = None) -> Picture | None:
    """The first SSTV picture in a recording. mode: force a mode (picture starts at the VIS or,
    without one, at the first sync pulse)."""
    x = resample(samples, rate)
    f = fm_track(x, WORK_RATE, smooth_n=3)
    hit = find_vis(f, WORK_RATE)
    if hit is None:
        if mode is None:
            return None
        return decode_track(f, WORK_RATE, MODES[mode], 0)
    m, t0 = hit
    return decode_track(f, WORK_RATE, MODES[mode] if mode else m, t0)


class Stream:
    """Live: audio blocks in, the picture as it grows out. After a picture (complete, or the
    signal gone for longer than a line) it searches for the next VIS code.

    forced (Start pressed): does not wait for a VIS code. The mode follows from the rhythm of the
    sync pulses and the picture is drawn from there on. It is closed when the signal stops or when
    the VIS code of the next picture comes by; a VIS code always goes before the rhythm."""

    JOIN_S = 6.0          # audio needed to be sure of the mode
    GONE_S = 5.0          # no rhythm for this long: the transmission is over

    def __init__(self, rate: int, forced: bool = False):
        self._rs = BlockResampler(rate)
        self._tb = TrackBuilder("fm", WORK_RATE, smooth_n=3)
        self._search_from = 0
        self._hit = None
        self.forced = forced
        self._joined = False                       # the picture in progress was found by its rhythm
        self.pictures: list[Picture] = []          # finished pictures

    def feed(self, block: np.ndarray):
        self._tb.feed(self._rs.feed(block))

    def flush(self):
        """End of the audio (recording finished, receiver stopped): process what is still held back."""
        self._tb.feed(np.zeros(0), final=True)

    def _join(self, f: np.ndarray) -> bool:
        """Start pressed and no VIS code: pick up the picture that is being sent now."""
        n = int(self.JOIN_S * WORK_RATE)
        if len(f) < n:
            return False
        mode, clear = mode_rhythm(f, WORK_RATE, self.JOIN_S)
        if mode is None or clear < 0.4:
            return False
        a = len(f) - n
        k = find_phase(f[a:], WORK_RATE, mode)
        if k is None:
            return False
        # back to the first group since Start (decode_track skips the lead itself)
        T = mode.group_s * WORK_RATE
        lead = sum(s[1] for s in mode.lead) * WORK_RATE
        first = a + k
        while first - T >= max(lead, a - 2 * WORK_RATE):
            first -= T
        while first < lead:
            first += T
        self._hit, self._joined = (mode, int(round(first - lead))), True
        return True

    def _poll_joined(self, f: np.ndarray) -> Picture:
        mode, t0 = self._hit
        nxt = find_vis(f, WORK_RATE, max(self._search_from, t0))
        self._search_from = max(t0, len(f) - int(1.2 * WORK_RATE))
        end = None
        if nxt is not None:                        # the next picture starts: this one is over
            end = nxt[1] - int(0.92 * WORK_RATE)
        elif len(f) - t0 > 2 * self.GONE_S * WORK_RATE and mode_rhythm(f, WORK_RATE, self.GONE_S)[1] < 0.2:
            end = len(f) - int(self.GONE_S * WORK_RATE)
        pic = decode_track(f if end is None else f[:max(end, t0)], WORK_RATE, mode, t0)
        pic.vis_heard = False
        if end is not None:
            pic.closed = True
        if pic.complete or pic.closed:
            self.pictures.append(pic)
            self._hit, self._joined, self.forced = nxt, False, False
        return pic

    def poll(self) -> Picture | None:
        f = self._tb.track
        if self._joined:
            return self._poll_joined(f)
        if self._hit is None:
            self._hit = find_vis(f, WORK_RATE, self._search_from)
            if self._hit is None:
                # nothing yet: next time only look at the last part again
                self._search_from = max(0, len(f) - int((1.2 if self.forced else 0.6) * WORK_RATE))
                if self.forced and self._join(f):
                    return self._poll_joined(f)
                return None
        mode, t0 = self._hit
        pic = decode_track(f, WORK_RATE, mode, t0)
        if pic.complete:
            self.pictures.append(pic)
            self._search_from = int(t0 + mode.seconds * WORK_RATE)
            self._hit = None
        return pic

    def status(self) -> dict:
        return signal_status(self._tb.track, WORK_RATE)


# ── encoder (tests) ──────────────────────────────────────────────────────────
def _vis_freqs(code: int) -> list:
    bits = [(code >> i) & 1 for i in range(7)]
    bits.append(sum(bits) % 2)
    seq = [(LEADER_HZ, 0.300), (SYNC_HZ, 0.010), (LEADER_HZ, 0.300), (SYNC_HZ, VIS_BIT_S)]
    seq += [(1100.0 if b else 1300.0, VIS_BIT_S) for b in bits]
    seq.append((SYNC_HZ, VIS_BIT_S))
    return seq


def encode(rgb: np.ndarray, mode: str, rate: int = WORK_RATE, clock_ppm: float = 0.0) -> np.ndarray:
    """An SSTV transmission of a picture (resized to the mode by nearest neighbour).
    clock_ppm: the sender's sound card runs this much fast (slant tests)."""
    m = MODES[mode]
    rgb = np.asarray(rgb)
    yy = (np.arange(m.height) * rgb.shape[0] / m.height).astype(int)
    xx = (np.arange(m.width) * rgb.shape[1] / m.width).astype(int)
    img = rgb[yy][:, xx].astype(float)
    ycc = rgb_to_ycc(img)
    k = 1.0 / (1 + clock_ppm * 1e-6)                # a fast clock makes every segment shorter
    pieces = [(f, d * k) for f, d in _vis_freqs(m.vis)]
    pieces += [((SYNC_HZ if s[0] == "sync" else s[2]), s[1] * k) for s in m.lead]
    lpg = m.lines_per_group

    def chan(name, line):
        if name in "RGB":
            return img[line, :, "RGB".index(name)]
        if name in ("Y0", "Y1"):
            return ycc[min(line + (name == "Y1"), m.height - 1), :, 0]
        rows = ycc[line: line + lpg]
        return rows[:, :, 1 if name == "RY" else 2].mean(axis=0)

    for g in range(m.height // lpg):
        line = g * lpg
        for seg in m.segments:
            if seg[0] == "sync":
                pieces.append((SYNC_HZ, seg[1] * k))
            elif seg[0] == "porch":
                pieces.append((seg[2], seg[1] * k))
            else:
                v = chan(seg[2], line)
                pieces.append((BLACK_HZ + v / 255 * (WHITE_HZ - BLACK_HZ), seg[1] * k))
    # per-sample frequency: a scan is an array of pixel frequencies over its duration
    total = sum(d for _f, d in pieces)
    n = int(total * rate) + 1
    fr = np.empty(n)
    t = 0.0
    for f, d in pieces:
        a, z = int(round(t * rate)), int(round((t + d) * rate))
        if np.ndim(f) == 0:
            fr[a:z] = f
        else:
            idx = ((np.arange(a, z) + 0.5) / rate - t) / d * len(f)
            fr[a:z] = np.asarray(f)[np.clip(idx.astype(int), 0, len(f) - 1)]
        t += d
    fr[int(round(t * rate)):] = LEADER_HZ
    return 0.5 * fm_signal(fr[:n], rate)
