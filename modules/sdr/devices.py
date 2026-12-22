"""
HAMIOS 6 — one interface for every SDR receiver.

A driver delivers complex64 IQ blocks to a callback, from its own thread:

    dev = open_device(info)            # info from list_devices()
    dev.set_rate(2_000_000); dev.set_freq(7_100_000)
    dev.start(lambda iq: ...)          # iq: np.complex64, scaled to about ±1
    dev.set_control("lna", 3)          # the controls the device has (dev.controls)
    dev.stop(); dev.close()

Control(key, label, kind, …): kind "slider" (lo, hi, step, unit), "toggle", or "choice" (choices).
The window builds its gain section from dev.controls, so each receiver shows its own.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Control:
    key: str
    label: str              # string key (hud/strings) or plain text
    kind: str               # slider | toggle | choice
    value: object = 0
    lo: float = 0
    hi: float = 1
    step: float = 1
    unit: str = ""
    choices: list = field(default_factory=list)     # [(value, label)]
    tip: str = ""


POWER_CONTROLS = ("biast", "antpwr")       # DC up the antenna cable


@dataclass
class DeviceInfo:
    kind: str               # sdrplay | hackrf | rtlsdr | test
    index: int
    serial: str
    name: str               # "SDRplay RSPdx-R2"

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.serial or self.index}"

    @property
    def power_key(self) -> str:
        """Where the antenna power (POWER_CONTROLS) of this one receiver is kept; "" = not remembered:
        without a serial number of its own it cannot be told from another receiver."""
        return f"power:{self.key}" if self.serial.strip("0") not in ("", "1") else ""

    @property
    def label(self) -> str:
        return f"{self.name} · {self.serial}" if self.serial else self.name


class Device:
    kind = ""
    name = ""
    freq_range = (0, 0)      # Hz
    overload = False                 # ADC overload reported by the receiver (SDRplay)
    overloads = 0
    gaps = 0                         # times the driver lost samples before they reached us
    rates: list[int] = []

    def __init__(self, info: DeviceInfo):
        self.info = info
        self.rate = self.rates[0] if self.rates else 0
        self.freq = 0
        self.controls: list[Control] = []
        self._cb = None
        self.running = False

    def control(self, key: str) -> Control | None:
        return next((c for c in self.controls if c.key == key), None)

    def value(self, key: str, default=None):
        c = self.control(key)
        return c.value if c is not None else default

    # to implement
    def open(self): ...
    def close(self): ...
    def start(self, cb): ...
    def stop(self): ...
    def set_freq(self, hz: int): ...
    def set_rate(self, rate: int): ...
    def set_control(self, key: str, value): ...


# ── built-in test signal: works without any receiver ──────────────────────
class TestDevice(Device):
    """A few stations around the tuned frequency: AM with a tone, NBFM, USB and LSB tones,
    keyed CW and a carrier, on noise. Lets you try every mode without hardware."""
    kind = "test"
    name = "Test signal"
    freq_range = (10_000, 6_000_000_000)
    rates = [1_024_000, 2_048_000, 250_000]

    def __init__(self, info: DeviceInfo):
        super().__init__(info)
        self.controls = [Control("noise", "sdr.c.noise", "slider", -90, -120, -60, 1, "dBFS")]
        self._th = None
        self._stop = threading.Event()
        self._n = 0

    def open(self):
        pass

    def close(self):
        self.stop()

    def set_freq(self, hz: int):
        self.freq = int(hz)

    def set_rate(self, rate: int):
        self.rate = int(rate)

    def set_control(self, key: str, value):
        c = self.control(key)
        if c is not None:
            c.value = value

    def start(self, cb):
        self._cb = cb
        self._stop.clear()
        self.running = True
        self._th = threading.Thread(target=self._run, daemon=True, name="sdr-test")
        self._th.start()

    def stop(self):
        self._stop.set()
        if self._th is not None:
            self._th.join(1.0)
        self._th = None
        self.running = False

    def stations(self) -> list[tuple[str, float, float]]:
        """(mode, offset Hz from the centre, level dBFS) — fixed in absolute frequency."""
        base = self.freq - self.freq % 100_000
        out = []
        for mode, off, lvl in (("AM", 25_000, -40), ("FM", -60_000, -45), ("USB", 10_000, -50),
                               ("LSB", -20_000, -52), ("CW", 40_000, -55), ("CAR", -35_000, -65)):
            out.append((mode, base + off - self.freq, lvl))
        return out

    def _run(self):
        rng = np.random.default_rng()
        blk = self.rate // 20                                  # 50 ms
        t_next = time.perf_counter()
        while not self._stop.is_set():
            fs = self.rate
            n = np.arange(self._n, self._n + blk)
            t = n / fs
            nl = 10 ** (float(self.value("noise", -90)) / 20)
            x = (rng.standard_normal(blk) + 1j * rng.standard_normal(blk)) * nl / np.sqrt(2)
            for mode, off, lvl in self.stations():
                if abs(off) > fs / 2 * 0.95:
                    continue
                a = 10 ** (lvl / 20)
                if mode == "AM":
                    bb = a * (1 + 0.6 * np.sin(2 * np.pi * 800 * t))
                elif mode == "FM":
                    bb = a * np.exp(1j * 3000 / 800 * np.sin(2 * np.pi * 800 * t))
                elif mode == "USB":
                    bb = a * np.exp(1j * 2 * np.pi * 1000 * t)
                elif mode == "LSB":
                    bb = a * np.exp(-1j * 2 * np.pi * 1200 * t)
                elif mode == "CW":
                    bb = a * ((t * 6) % 1 < 0.5)
                else:
                    bb = a * np.ones(blk)
                x = x + bb * np.exp(2j * np.pi * off * t)
            self._n += blk
            if self._cb is not None:
                self._cb(x.astype(np.complex64))
            t_next += blk / fs
            d = t_next - time.perf_counter()
            if d > 0:
                time.sleep(d)
            else:
                t_next = time.perf_counter()


def list_devices() -> tuple[list[DeviceInfo], dict[str, str]]:
    """Every receiver that answers, plus the test signal. Second value: {kind: problem} for the window."""
    out: list[DeviceInfo] = []
    problems: dict[str, str] = {}
    from . import hackrf, rtlsdr, sdrplay
    for mod in (sdrplay, hackrf, rtlsdr):
        try:
            out += mod.enumerate()
        except Exception as e:                             # missing library, service down …
            problems[mod.KIND] = ("service_stopped" if type(e).__name__ == "ServiceStopped"
                                  else str(e) or type(e).__name__)
    out.append(DeviceInfo("test", 0, "", "Test signal"))
    return out, problems


def open_device(info: DeviceInfo) -> Device:
    if info.kind == "test":
        d = TestDevice(info)
    else:
        from . import hackrf, rtlsdr, sdrplay
        mod = {"sdrplay": sdrplay, "hackrf": hackrf, "rtlsdr": rtlsdr}[info.kind]
        d = mod.Driver(info)
    d.open()
    return d
