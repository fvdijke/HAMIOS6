"""
Digital-mode receiver: sound card -> T/R periods (15 s FT8, 2 min WSPR, ...) -> decoder.

SlotCollector (no Qt) keeps the last seconds of audio with a clock: per audio
block it notes when it arrived, and the earliest arrival estimate wins (an
audio block is never early, only late). At the end of each slot it cuts the
slot out, resamples it to 12 000 samples/s and hands it to the decoder.

DigiReceiver (Qt) reads the chosen input with QtMultimedia, feeds the
collector, decodes in a background thread and reports through signals: the
decodes per slot, the audio level, a spectrum line for the waterfall and its
state. Receive only: HAMIOS never transmits.
"""

from __future__ import annotations

import collections
import threading
import time
from dataclasses import dataclass

import numpy as np

from .ftx import SAMPLE_RATE, Decode
from .modes import SPECS

# audio kept (s): one period of the current mode plus a margin
_MARGIN_S = 10.0


@dataclass
class SlotResult:
    mode: str
    slot_start: float          # epoch s (UTC)
    decodes: list[Decode]
    seconds: float             # decode time
    level_db: float            # average level of the slot (dBFS)


def _lowpass(rate: int, cutoff: float, taps: int = 101) -> np.ndarray:
    n = np.arange(taps) - (taps - 1) / 2
    h = np.sinc(2 * cutoff / rate * n) * np.hamming(taps)
    return h / h.sum()


def resample_to_12k(x: np.ndarray, rate: int) -> np.ndarray:
    """Mono float audio at any rate -> 12 000 samples/s."""
    x = np.asarray(x, dtype=np.float64)
    if rate == SAMPLE_RATE or len(x) == 0:
        return x
    if rate > SAMPLE_RATE:
        x = np.convolve(x, _lowpass(rate, 5000.0), mode="same")
    if rate % SAMPLE_RATE == 0:
        return x[::rate // SAMPLE_RATE]
    n_out = int(len(x) * SAMPLE_RATE / rate)
    return np.interp(np.arange(n_out) * rate / SAMPLE_RATE, np.arange(len(x)), x)


class SlotCollector:
    """Audio with time stamps -> whole slots."""

    def __init__(self, rate: int, mode: str = "FT8"):
        self.rate = int(rate)
        self.mode = mode
        self._chunks: collections.deque[np.ndarray] = collections.deque()
        self._n = 0                      # samples received in total
        self._n_first = 0                # sample index of the first kept sample
        self._offsets: collections.deque[float] = collections.deque(maxlen=200)
        self._last_slot = None

    def feed(self, samples: np.ndarray, arrived: float) -> None:
        if len(samples) == 0:
            return
        self._chunks.append(np.asarray(samples, dtype=np.float32))
        self._n += len(samples)
        # epoch time of sample 0; a block is never early, so the smallest value is the best
        self._offsets.append(arrived - self._n / self.rate)
        keep = int((SPECS[self.mode].period + _MARGIN_S) * self.rate)
        while self._chunks and self._n - self._n_first - len(self._chunks[0]) >= keep:
            self._n_first += len(self._chunks.popleft())

    @property
    def t0(self) -> float | None:
        return min(self._offsets) if self._offsets else None

    def _segment(self, t_start: float, t_end: float) -> np.ndarray | None:
        t0 = self.t0
        if t0 is None:
            return None
        i0 = int(round((t_start - t0) * self.rate))
        i1 = int(round((t_end - t0) * self.rate))
        if i1 > self._n or i1 <= self._n_first:
            return None
        data = np.concatenate(self._chunks) if len(self._chunks) > 1 else self._chunks[0]
        lo = max(i0, self._n_first)
        seg = data[lo - self._n_first:i1 - self._n_first]
        if lo > i0:                                   # started listening during the slot
            missing = lo - i0
            if missing > 2.0 * self.rate:
                return None
            seg = np.concatenate([np.zeros(missing, dtype=np.float32), seg])
        return seg

    def poll(self, now: float):
        """-> (slot_start, audio at 12 kHz) once per slot, when its audio is in; else None."""
        sp = SPECS[self.mode]
        slot = sp.period
        start = (now // slot) * slot
        cut = sp.cut
        if now - start < cut:
            start -= slot                             # previous slot (if not done yet)
            if now - start > slot + 3.0:
                return None
        if self._last_slot is not None and start <= self._last_slot:
            return None
        seg = self._segment(start, start + cut)
        if seg is None:
            return None
        self._last_slot = start
        return start, resample_to_12k(seg, self.rate)

    def recent(self, seconds: float) -> np.ndarray:
        n = int(seconds * self.rate)
        out, have = [], 0
        for c in reversed(self._chunks):
            out.append(c)
            have += len(c)
            if have >= n:
                break
        if not out:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(out[::-1])[-n:]


def level_dbfs(x: np.ndarray) -> float:
    if len(x) == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
    return 20.0 * np.log10(max(rms, 1e-6))


def spectrum_db(x: np.ndarray, rate: int, f_max: float = 3000.0, bins: int = 300) -> np.ndarray:
    """dB per bin from 0 to f_max Hz, for one waterfall line."""
    if len(x) < 256:
        return np.full(bins, -120.0)
    w = np.hanning(len(x))
    p = np.abs(np.fft.rfft(x * w)) ** 2
    f = np.fft.rfftfreq(len(x), 1.0 / rate)
    edges = np.linspace(0, f_max, bins + 1)
    idx = np.clip(np.searchsorted(f, edges), 0, len(p) - 1)
    out = np.array([p[a:max(b, a + 1)].mean() for a, b in zip(idx[:-1], idx[1:])])
    return 10.0 * np.log10(out + 1e-12)


# ── Qt part ────────────────────────────────────────────────────────────────
try:
    from PySide6.QtCore import QObject, QTimer, Signal
except ImportError:                                   # pragma: no cover
    QObject = object


def input_devices() -> list[tuple[str, str]]:
    """[(id, description)] of the sound inputs; empty when QtMultimedia is missing."""
    try:
        from PySide6.QtMultimedia import QMediaDevices
    except ImportError:
        return []
    return [(bytes(d.id()).decode("utf-8", "replace"), d.description()) for d in QMediaDevices.audioInputs()]


SDR_RATE = 48_000                     # audio rate of the SDR engine


class DigiReceiver(QObject):
    decoded = Signal(object)          # SlotResult
    level = Signal(float)             # dBFS, ~10× per second
    spectrum = Signal(object)         # np.ndarray of dB, 0..3000 Hz
    state = Signal(str)               # "off", "listening", "paused", "no_device", "error"
    _result = Signal(object)
    _sdr_audio = Signal(object)       # audio from the SDR engine's thread → this (GUI) thread

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mode = "FT8"
        self.device_id = ""
        self.device_name = ""
        self.paused = False
        self._decoders: dict = {}                 # built on first use
        self._source = None
        self._io = None
        self._fmt = None
        self._collector: SlotCollector | None = None
        self._busy = False
        self._state = "off"
        self.decode_enabled = True                # off while a picture mode (SSTV/WEFAX/APT) listens
        self.taps: list = []                      # callables getting every audio block (mono float32)
        self._result.connect(self._on_result)
        self._sdr = None                          # SDR engine while listening to the SDR instead of a sound card
        self._sdr_tap = None
        self._sdr_audio.connect(lambda x: self._feed(x) if self._sdr is not None else None)  # late blocks after a switch: dropped
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._tick)

    # ── control ──
    def is_running(self) -> bool:
        return self._source is not None or self._sdr is not None

    @property
    def from_sdr(self) -> bool:
        return self._sdr is not None

    @property
    def rate(self) -> int:
        """Sample rate of the sound input (0 while stopped)."""
        if self._sdr is not None:
            return SDR_RATE
        return self._fmt.sampleRate() if self._fmt is not None and self._source is not None else 0

    def start_sdr(self, engine) -> bool:
        """Listen to the SDR window's demodulated audio (48 kHz mono) instead of a sound card."""
        self.stop()
        self._sdr = engine
        self.device_name = "SDR"
        self._collector = SlotCollector(SDR_RATE, self.mode)
        emit = self._sdr_audio.emit

        def tap(x):                                  # engine thread: hand a copy to the GUI thread
            emit(np.array(x, dtype=np.float32, copy=True))
        self._sdr_tap = tap
        engine.taps.append(tap)
        self._timer.start()
        self._set_state("paused" if self.paused else "listening")
        return True

    def current_state(self) -> str:
        return self._state

    def _set_state(self, s: str):
        if s != self._state:
            self._state = s
            self.state.emit(s)

    def start(self, device_id: str = "") -> bool:
        self.stop()
        try:
            from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
        except ImportError:
            self._set_state("error")
            return False
        devs = QMediaDevices.audioInputs()
        dev = next((d for d in devs if bytes(d.id()).decode("utf-8", "replace") == device_id), None)
        if dev is None:
            dev = QMediaDevices.defaultAudioInput()
            if dev.isNull():
                self._set_state("no_device")
                return False
        fmt = dev.preferredFormat()
        for sf in (QAudioFormat.SampleFormat.Float, QAudioFormat.SampleFormat.Int16):
            f2 = QAudioFormat(fmt)
            f2.setSampleFormat(sf)
            if dev.isFormatSupported(f2):
                fmt = f2
                break
        self._fmt = fmt
        self.device_id = bytes(dev.id()).decode("utf-8", "replace")
        self.device_name = dev.description()
        self._collector = SlotCollector(fmt.sampleRate(), self.mode)
        self._source = QAudioSource(dev, fmt, self)
        self._source.setBufferSize(int(fmt.sampleRate() * fmt.bytesPerFrame() * 0.2))
        self._io = self._source.start()
        if self._io is None:
            self.stop()
            self._set_state("error")
            return False
        self._io.readyRead.connect(self._read)
        self._timer.start()
        self._set_state("paused" if self.paused else "listening")
        return True

    def stop(self):
        self._timer.stop()
        if self._sdr is not None:
            try:
                self._sdr.taps.remove(self._sdr_tap)
            except (ValueError, AttributeError):
                pass
        self._sdr = self._sdr_tap = None
        if self._source is not None:
            try:
                self._source.stop()
            except RuntimeError:
                pass
            self._source.deleteLater()
        self._source = self._io = None
        self._collector = None
        self._set_state("off")

    def set_mode(self, mode: str):
        if mode in SPECS and SPECS[mode].ready and mode != self.mode:
            self.mode = mode
            if self._collector is not None:
                self._collector.mode = mode
                self._collector._last_slot = None

    def set_paused(self, on: bool):
        self.paused = bool(on)
        if self._source is not None:
            self._set_state("paused" if on else "listening")

    # ── audio ──
    def _read(self):
        if self._io is None or self._fmt is None:
            return
        raw = bytes(self._io.readAll().data())
        if not raw:
            return
        from PySide6.QtMultimedia import QAudioFormat
        sf = self._fmt.sampleFormat()
        if sf == QAudioFormat.SampleFormat.Float:
            x = np.frombuffer(raw, dtype=np.float32)
        elif sf == QAudioFormat.SampleFormat.Int16:
            x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        elif sf == QAudioFormat.SampleFormat.Int32:
            x = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
        else:                                                    # UInt8
            x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        ch = max(1, self._fmt.channelCount())
        if ch > 1:
            x = x[:len(x) // ch * ch].reshape(-1, ch)[:, 0]     # left channel (the radio)
        self._feed(x)

    def _feed(self, x: np.ndarray):
        if self._collector is not None:
            self._collector.feed(x, time.time())
        if not self.paused:
            for tap in list(self.taps):
                tap(x)

    def _tick(self):
        c = self._collector
        if c is None:
            return
        recent = c.recent(0.1)
        self.level.emit(level_dbfs(recent))
        if not self.paused:
            self.spectrum.emit(spectrum_db(c.recent(0.16), c.rate))
        if self._busy:
            return
        got = c.poll(time.time())
        if not self.decode_enabled:
            return
        if got is None or self.paused:
            return
        start, audio = got
        self._busy = True
        mode = self.mode
        dec = self._decoders.get(mode)
        if dec is None:
            dec = self._decoders[mode] = SPECS[mode].factory()

        def work():
            t = time.time()
            try:
                res = dec.decode(audio)
            except Exception:                       # a bad slot must not stop the receiver
                res = []
            self._result.emit(SlotResult(mode, start, res, time.time() - t, level_dbfs(audio)))
        threading.Thread(target=work, daemon=True, name="digi-decode").start()

    def _on_result(self, res: SlotResult):
        self._busy = False
        self.decoded.emit(res)
