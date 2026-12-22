"""
HAMIOS 6 — SDR receiver engine: one receiver, one demodulator, sound and spectrum.

    eng = SdrEngine()
    eng.start(info)                    # opens the device, starts the DSP thread
    eng.tune(7_130_000)                # VFO; the centre moves along when the VFO leaves the band
    eng.set_mode("LSB"); eng.set_bw(2700)
    eng.lines()                        # new spectrum lines (dBFS, full span) since the last call
    eng.audio(n)                       # up to n float32 samples at 48 kHz for the sound card
    eng.stop()

The device thread only queues IQ; the DSP thread demodulates and makes about 25 spectrum
lines a second; the window pulls both with a timer. When the DSP falls behind, the oldest
IQ blocks are dropped (a short gap is better than growing latency).
"""

from __future__ import annotations

import collections
import queue
import sys
import threading
import time

import numpy as np

from . import dsp
from .devices import Device, DeviceInfo, open_device

EDGE = 0.42            # VFO further than this fraction of the rate from the centre: retune the centre


class SdrEngine:
    def __init__(self):
        self.dev: Device | None = None
        self.demod = dsp.Demod(2_000_000)
        self.spec = dsp.Spectrum(4096)
        self.vfo = 7_100_000
        self.center = 7_100_000
        self.fps = 25
        self.volume = 0.7
        self.muted = False
        self.error = ""
        self._dsp_error = ""          # the part of error that came from the DSP thread
        self._iq: queue.Queue = queue.Queue(maxsize=4096)   # receivers deliver small blocks (SDRplay ~1000 samples)
        self._audio = collections.deque()
        self._audio_n = 0
        self.load = 0.0
        self.floor_db = None          # median spectrum level, dBFS per bin
        self._lines = collections.deque(maxlen=64)
        self._lock = threading.Lock()
        self._th: threading.Thread | None = None
        self._stop = threading.Event()
        self._specbuf = np.zeros(0, np.complex64)
        self._last_line = 0.0
        self.dropped = 0
        self.taps: list = []            # callables(float32 audio @ 48 kHz), e.g. a decoder

    # ── life cycle ──
    @property
    def running(self) -> bool:
        return self.dev is not None and self.dev.running

    def start(self, info: DeviceInfo, rate: int | None = None) -> Device:
        self.stop()
        self.error = ""
        dev = open_device(info)
        try:
            if rate and rate in dev.rates:
                dev.set_rate(rate)
            self.dev = dev
            self.center = self._center_for(self.vfo)
            dev.set_freq(self.center)
            self.demod.set_rate(dev.rate)
            self._sync_offset()
            self._stop.clear()
            self._th = threading.Thread(target=self._run, daemon=True, name="sdr-dsp")
            self._th.start()
            # the receiver's callback thread must get the interpreter quickly (SDRplay calls every ~0.3 ms):
            # switch threads every 0.5 ms instead of 5 ms while receiving
            self._switch = sys.getswitchinterval()
            sys.setswitchinterval(0.0005)
            dev.start(self._on_iq)
        except Exception:
            self.stop()
            raise
        return dev

    def stop(self):
        self._stop.set()
        if getattr(self, "_switch", None):
            sys.setswitchinterval(self._switch)
            self._switch = None
        dev, self.dev = self.dev, None
        if dev is not None:
            try:
                dev.stop()
            finally:
                dev.close()
        if self._th is not None:
            self._th.join(1.5)
        self._th = None
        with self._lock:
            self._audio.clear()
            self._audio_n = 0
            self._lines.clear()
        while not self._iq.empty():
            try:
                self._iq.get_nowait()
            except queue.Empty:
                break

    # ── controls ──
    @property
    def rate(self) -> int:
        return self.dev.rate if self.dev is not None else self.demod.fs

    def _center_for(self, vfo: int) -> int:
        """A centre that keeps the VFO a little off the middle (away from the DC spike)."""
        off = int(self.rate * 0.1)
        lo, hi = (self.dev.freq_range if self.dev is not None else (0, 10 ** 10))
        return int(min(max(vfo - off, lo), hi))

    def tune(self, hz: int):
        hz = int(hz)
        if self.dev is not None:
            lo, hi = self.dev.freq_range
            hz = int(min(max(hz, lo), hi + self.rate // 2))
        self.vfo = max(0, hz)
        if abs(self.vfo - self.center) > self.rate * EDGE:
            self.set_center(self._center_for(self.vfo))
        else:
            self._sync_offset()

    def set_center(self, hz: int):
        self.center = int(hz)
        if self.dev is not None:
            self.dev.set_freq(self.center)
            self.center = self.dev.freq
        with self._lock:
            self._lines.clear()
        self.spec.avg = None
        self._sync_offset()

    def _sync_offset(self):
        self.demod.set(offset=self.vfo - self.center)

    def set_mode(self, mode: str, bw: int | None = None):
        bw = bw if bw is not None else dsp.BANDWIDTHS[mode][1]
        self.demod.set(mode=mode, bw=bw)

    def set_bw(self, bw: int):
        self.demod.set(bw=bw)

    def set_rate(self, rate: int):
        if self.dev is None:
            return
        self.dev.set_rate(rate)
        self.demod.set_rate(self.dev.rate)
        self.set_center(self._center_for(self.vfo))

    def set_fft(self, size: int):
        self.spec.set_size(size)

    # ── data for the window ──
    def lines(self) -> list[np.ndarray]:
        with self._lock:
            out = list(self._lines)
            self._lines.clear()
        return out

    def audio(self, n: int) -> np.ndarray:
        """Up to n frames (k, 2) left/right; empty when nothing is ready."""
        with self._lock:
            parts, got = [], 0
            while self._audio and got < n:
                a = self._audio[0]
                take = min(len(a), n - got)
                parts.append(a[:take])
                if take == len(a):
                    self._audio.popleft()
                else:
                    self._audio[0] = a[take:]
                got += take
            self._audio_n -= got
        return np.concatenate(parts) if parts else np.zeros((0, 2), np.float32)

    def snr_db(self) -> float | None:
        """Channel level above the noise in the same bandwidth (from the spectrum's floor)."""
        if self.floor_db is None or not self.rate:
            return None
        bw = max(100.0, float(self.demod.bw) - (dsp.SSB_LOW if self.demod.mode in ("USB", "LSB") else 0))
        # per-bin noise → channel: bandwidth/bin width, Blackman-Harris noise bandwidth 2 bins,
        # +2 dB for taking the median of log-averaged noise (it sits below the mean)
        noise = self.floor_db + 2.0 + 10 * np.log10(bw / self.rate * self.spec.size / 2.0)
        return float(self.demod.level_db - noise)

    def audio_backlog(self) -> int:
        return self._audio_n

    # ── threads ──
    def _on_iq(self, iq: np.ndarray):
        try:
            self._iq.put_nowait(iq)
        except queue.Full:
            try:
                self._iq.get_nowait()                     # drop the oldest
                self.dropped += 1
                self._iq.put_nowait(iq)
            except (queue.Empty, queue.Full):
                pass

    def _run(self):
        while not self._stop.is_set():
            try:
                iq = self._iq.get(timeout=0.2)
            except queue.Empty:
                continue
            # gather whatever is waiting into one chunk (up to ~60 ms): numpy works per call, so many
            # small blocks cost far more than one large one and the DSP would fall behind real time
            parts, n = [iq], len(iq)
            want = max(4096, int(self.rate * 0.06))
            until = time.perf_counter() + 0.1
            while n < want:                                # wait for the rest (sleeping, so the driver thread runs)
                left = until - time.perf_counter()
                if left <= 0 or self._stop.is_set():
                    break
                try:
                    b = self._iq.get(timeout=left)
                except queue.Empty:
                    break
                parts.append(b)
                n += len(b)
            if len(parts) > 1:
                iq = np.concatenate(parts)
            t0 = time.perf_counter()
            try:
                self._process(iq)
                if self._dsp_error:                       # it works again: the window need not show it any more
                    if self.error == self._dsp_error:
                        self.error = ""
                    self._dsp_error = ""
            except Exception as e:                        # keep running; the window shows it
                self.error = self._dsp_error = f"{type(e).__name__}: {e}"
            if self.rate:                                  # share of real time spent on DSP (100 % = cannot keep up)
                busy = (time.perf_counter() - t0) / (len(iq) / self.rate)
                self.load = 0.9 * self.load + 0.1 * busy

    def _process(self, iq: np.ndarray):
        a = self.demod.process(iq)
        if len(a):
            mono = a.mean(axis=1).astype(np.float32) if a.ndim == 2 else a
            for tap in list(self.taps):                   # decoders get mono
                try:
                    tap(mono)
                except Exception:
                    pass
            if a.ndim == 1:
                a = np.column_stack((a, a))                # the sound card always gets left + right
            out = a * (0.0 if self.muted else self.volume)
            with self._lock:
                self._audio.append(out.astype(np.float32))
                self._audio_n += len(out)
                while self._audio_n > int(dsp.AUDIO_RATE * 0.8) and len(self._audio) > 1:   # far behind: catch up
                    self._audio_n -= len(self._audio.popleft())
        now = time.perf_counter()
        n = self.spec.size
        self._specbuf = np.concatenate((self._specbuf, iq))[-n:]
        if now - self._last_line >= 1 / self.fps and len(self._specbuf) >= n:
            self._last_line = now
            line = self.spec.line(self._specbuf)
            if line is not None:
                fl = float(np.median(line))                # noise floor per FFT bin (most bins hold no signal)
                self.floor_db = fl if self.floor_db is None else 0.9 * self.floor_db + 0.1 * fl
                with self._lock:
                    self._lines.append(line.copy())
