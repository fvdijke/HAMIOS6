"""Live picture decoding next to the receiver: audio blocks in (from any thread), snapshots of the
picture as it grows out (Qt signals, delivered in the GUI thread).

The decoding runs in its own thread, at most every couple of seconds; how often adapts to how long
a poll takes (a long WEFAX chart is decoded again as a whole on every poll). After a finished
picture, or a long stretch without one, the stream starts afresh so memory stays bounded."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QObject, Signal

from . import sstv, wefax
from .common import WORK_RATE

KINDS = ("SSTV", "WEFAX")

# audio kept while nothing is found (s): then the stream starts again
IDLE_LIMIT_S = {"SSTV": 120.0, "WEFAX": 25 * 60.0}
# a picture that never finishes is closed after this much audio (s)
MAX_S = {"SSTV": 10 * 60.0, "WEFAX": 40 * 60.0}


@dataclass
class Snapshot:
    kind: str
    result: object = None          # sstv.Picture | wefax.Chart | None
    started: float = 0.0           # wall clock (epoch s) where the picture starts, 0 = nothing yet
    audio_s: float = 0.0           # audio in the current stream (s)
    complete: bool = False         # finished: saved and the stream started again
    status: dict | None = None     # what the signal looks like now (wefax/sstv.signal_status)
    forced: bool = False           # decoding since Start was pressed (no start tone or VIS code needed)


def image_of(kind: str, res) -> np.ndarray | None:
    """The picture to show: RGB (h, w, 3) for SSTV, grey (h, w) for WEFAX."""
    if res is None:
        return None
    return res.rgb if kind == "SSTV" else res.gray


def lines_of(kind: str, res) -> tuple[int, int | None]:
    """(lines received, lines in total or None when open-ended)."""
    if res is None:
        return 0, None
    if kind == "SSTV":
        return res.lines, res.mode.height
    return res.lines, None


def decode_file(kind: str, samples: np.ndarray, rate: int, lpm: int | None = None):
    """A whole recording at once (the 'Open recording' button)."""
    if kind == "SSTV":
        return sstv.decode(samples, rate)
    return wefax.decode(samples, rate, lpm)


class LiveImager(QObject):
    update = Signal(object)        # Snapshot, every poll
    done = Signal(object)          # Snapshot of a finished picture

    def __init__(self, kind: str, rate: int, lpm: int | None = None, parent=None):
        super().__init__(parent)
        if kind not in KINDS:
            raise ValueError(kind)
        self.kind, self.rate, self.lpm = kind, int(rate), lpm
        self._lock = threading.Lock()
        self._pending: list[np.ndarray] = []
        self._want_reset = False
        self._want_force = False
        self._want_finish = False
        self._stop = threading.Event()
        self._wake = threading.Event()            # Start/Stop pressed: do the next step right away
        self._thread: threading.Thread | None = None
        self.interval = 2.0
        self._new_stream()

    def _new_stream(self, forced: bool = False):
        if self.kind == "SSTV":
            self._stream = sstv.Stream(self.rate, forced=forced)
        else:
            self._stream = wefax.Stream(self.rate, self.lpm, forced=forced)
        self._t0 = 0.0                 # wall clock of the first audio in this stream
        self._fed = 0                  # samples fed (at self.rate)
        self._last_seen = 0.0          # audio_s when something was last found

    # ── called from any thread ──
    def feed(self, block: np.ndarray):
        if len(block):
            with self._lock:
                self._pending.append(np.asarray(block, np.float32).copy())

    def reset(self):
        """Start again (the 'Start again' button): drops the picture in progress."""
        with self._lock:
            self._pending.clear()
            self._want_reset = True

    def force_start(self):
        """Start now (the 'Start' button): decode from here on without waiting for the start tone and
        the phasing lines (WEFAX) or the VIS code (SSTV); speed or mode follow from the picture itself."""
        with self._lock:
            self._pending.clear()
            self._want_force = True
            self._want_finish = False
        self.interval = 2.0
        self._wake.set()

    def finish(self):
        """Stop (after Start): close the picture as it is — saved like a complete one when it has
        lines — and listen for a start tone or VIS code again."""
        with self._lock:
            self._want_finish = True
        self._wake.set()

    @property
    def forced(self) -> bool:
        return bool(getattr(self._stream, "forced", False))

    def set_lpm(self, lpm: int | None):
        self.lpm = lpm
        self.reset()

    # ── the work ──
    def step(self, final: bool = False) -> Snapshot:
        """Feed what came in, decode, and report. Runs in the worker thread (or directly in tests)."""
        with self._lock:
            blocks, self._pending = self._pending, []
            finish_now, self._want_finish = self._want_finish, False
            if self._want_reset:
                self._want_reset = False
                self._new_stream()
            if self._want_force:
                self._want_force = False
                self._new_stream(forced=True)
        if blocks:
            x = np.concatenate(blocks)
            if not self._t0:
                self._t0 = time.time() - len(x) / self.rate
            self._fed += len(x)
            self._stream.feed(x)
        if final:
            self._stream.flush()
        try:
            res = self._stream.poll()
        except Exception:                      # a bad stretch of audio must not stop the decoder
            res = None
        audio_s = self._fed / self.rate
        snap = Snapshot(self.kind, res, self._t0 + res.start_s if res is not None else 0.0, audio_s,
                        forced=self.forced)
        if self.kind in ("WEFAX", "SSTV"):
            try:
                snap.status = self._stream.status()
            except Exception:
                snap.status = None
        if res is not None and getattr(res, "lines", 0) > 0:
            self._last_seen = audio_s
        finished = False
        if res is not None:
            if self.kind == "SSTV":
                finished = res.complete or res.closed
            elif self.kind == "WEFAX":
                finished = res.stopped and res.lines > 0
            if not finished and audio_s - res.start_s >= MAX_S[self.kind] and res.lines > 0:
                finished = True
            if (final or finish_now) and res.lines > 0:
                finished = True
        if finish_now and not finished:
            self._new_stream()                     # Stop before any line: just listen again
        if finished:
            snap.complete = True
            self.done.emit(snap)
            if not getattr(res, "closed", False) or finish_now or final:
                self._new_stream()                 # closed by the next VIS code: that picture goes on here
        elif audio_s - self._last_seen > IDLE_LIMIT_S[self.kind] and (res is None or res.lines == 0):
            self._new_stream(forced=self.forced)   # nothing for a long time: bounded memory
        self.update.emit(snap)
        return snap

    def start(self):
        if self._thread is not None:
            return
        self._stop.clear()

        def loop():
            while not self._stop.is_set():
                self._wake.wait(self.interval)
                self._wake.clear()
                if self._stop.is_set():
                    break
                t = time.monotonic()
                self.step()
                took = time.monotonic() - t
                self.interval = min(10.0, max(2.0, 4 * took))
        self._thread = threading.Thread(target=loop, daemon=True, name=f"imaging-{self.kind}")
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._wake.set()
        self._thread = None
