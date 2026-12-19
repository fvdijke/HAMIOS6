"""
HAMIOS 6 — RTL-SDR sticks through librtlsdr (rtlsdr.dll; on Windows with the WinUSB driver from Zadig).

8-bit IQ, about 24 MHz – 1.7 GHz (HF with direct sampling, or the RTL-SDR Blog V4's own
upconverter), up to 2.4 MS/s. A reader thread pulls blocks with rtlsdr_read_sync; settings
from the window are queued and applied between two blocks, so the library is used by one
thread only.
"""

from __future__ import annotations

import ctypes as C
import queue
import threading

import numpy as np

from .devices import Control, Device, DeviceInfo

KIND = "rtlsdr"
BLOCK = 1 << 17                     # bytes per read (65536 samples, 27 ms at 2.4 MS/s)


def _lib():
    from . import libs
    lib = libs.load(KIND)
    if not getattr(lib, "_hamios_typed", False):
        lib.rtlsdr_get_device_count.restype = C.c_uint32
        lib.rtlsdr_get_device_name.restype = C.c_char_p
        lib.rtlsdr_get_device_name.argtypes = [C.c_uint32]
        lib.rtlsdr_get_device_usb_strings.argtypes = [C.c_uint32, C.c_char_p, C.c_char_p, C.c_char_p]
        lib.rtlsdr_open.argtypes = [C.POINTER(C.c_void_p), C.c_uint32]
        lib.rtlsdr_close.argtypes = [C.c_void_p]
        lib.rtlsdr_set_center_freq.argtypes = [C.c_void_p, C.c_uint32]
        lib.rtlsdr_set_sample_rate.argtypes = [C.c_void_p, C.c_uint32]
        lib.rtlsdr_set_freq_correction.argtypes = [C.c_void_p, C.c_int]
        lib.rtlsdr_get_tuner_gains.argtypes = [C.c_void_p, C.POINTER(C.c_int)]
        lib.rtlsdr_set_tuner_gain_mode.argtypes = [C.c_void_p, C.c_int]
        lib.rtlsdr_set_tuner_gain.argtypes = [C.c_void_p, C.c_int]
        lib.rtlsdr_set_agc_mode.argtypes = [C.c_void_p, C.c_int]
        lib.rtlsdr_set_direct_sampling.argtypes = [C.c_void_p, C.c_int]
        lib.rtlsdr_set_offset_tuning.argtypes = [C.c_void_p, C.c_int]
        lib.rtlsdr_reset_buffer.argtypes = [C.c_void_p]
        lib.rtlsdr_read_sync.argtypes = [C.c_void_p, C.c_void_p, C.c_int, C.POINTER(C.c_int)]
        if hasattr(lib, "rtlsdr_set_bias_tee"):
            lib.rtlsdr_set_bias_tee.argtypes = [C.c_void_p, C.c_int]
        lib._hamios_typed = True
    return lib


def enumerate() -> list[DeviceInfo]:                      # noqa: A001
    lib = _lib()
    out = []
    for i in range(lib.rtlsdr_get_device_count()):
        m, p, s = (C.create_string_buffer(256) for _ in range(3))
        name = "RTL-SDR"
        serial = ""
        if lib.rtlsdr_get_device_usb_strings(i, m, p, s) == 0:
            prod = p.value.decode("ascii", "replace").strip()
            serial = s.value.decode("ascii", "replace").strip()
            if "blog" in (m.value + p.value).decode("ascii", "replace").lower():
                name = "RTL-SDR Blog"
            elif prod:
                name = f"RTL-SDR ({prod})"
        out.append(DeviceInfo(KIND, i, serial, name))
    return out


class Driver(Device):
    kind = KIND
    name = "RTL-SDR"
    freq_range = (500_000, 1_766_000_000)
    rates = [2_400_000, 2_048_000, 1_024_000, 250_000]

    def __init__(self, info: DeviceInfo):
        super().__init__(info)
        self.name = info.name
        self.rate = 2_048_000
        self.freq = 100_000_000
        self._lib = None
        self._dev = C.c_void_p()
        self._cmds: queue.Queue = queue.Queue()
        self._th = None
        self._stop = threading.Event()
        self.gains: list[int] = []        # tenths of a dB

    def open(self):
        lib = self._lib = _lib()
        if lib.rtlsdr_open(C.byref(self._dev), self.info.index) != 0:
            raise RuntimeError("RTL-SDR: cannot open (in use, or no WinUSB driver — see Zadig)")
        n = lib.rtlsdr_get_tuner_gains(self._dev, None)
        arr = (C.c_int * max(1, n))()
        if n > 0:
            lib.rtlsdr_get_tuner_gains(self._dev, arr)
        self.gains = sorted(arr[i] for i in range(max(0, n)))
        g = self.gains or [0]
        self.controls = [
            Control("gain", "sdr.c.rfgain", "slider", len(g) * 3 // 4, 0, len(g) - 1, 1, "",
                    choices=[(i, f"{v / 10:.1f} dB") for i, v in enumerate(g)], tip="sdr.c.rfgain_tip"),
            Control("tagc", "sdr.c.tagc", "toggle", False, tip="sdr.c.tagc_tip"),
            Control("ragc", "sdr.c.ragc", "toggle", False, tip="sdr.c.ragc_tip"),
            Control("direct", "sdr.c.direct", "choice", 0,
                    choices=[(0, "sdr.c.direct0"), (1, "I"), (2, "Q")], tip="sdr.c.direct_tip"),
            Control("offset", "sdr.c.offset", "toggle", False, tip="sdr.c.offset_tip"),
            Control("ppm", "sdr.c.ppm", "slider", 0, -100, 100, 1, "ppm"),
        ]
        if hasattr(lib, "rtlsdr_set_bias_tee"):
            self.controls.append(Control("biast", "sdr.c.biast", "toggle", False, tip="sdr.c.biast_tip"))
        lib.rtlsdr_set_sample_rate(self._dev, int(self.rate))
        lib.rtlsdr_set_center_freq(self._dev, int(self.freq))
        for c in self.controls:
            self._apply(c.key, c.value)
        lib.rtlsdr_reset_buffer(self._dev)

    def close(self):
        self.stop()
        if self._lib is not None and self._dev:
            self._lib.rtlsdr_close(self._dev)
        self._dev = C.c_void_p()
        self._lib = None

    def _apply(self, key: str, value):
        lib, d = self._lib, self._dev
        if lib is None or not d:
            return
        if key == "gain" and self.gains:
            if not self.value("tagc", False):
                lib.rtlsdr_set_tuner_gain_mode(d, 1)
                lib.rtlsdr_set_tuner_gain(d, self.gains[int(min(max(0, value), len(self.gains) - 1))])
        elif key == "tagc":
            lib.rtlsdr_set_tuner_gain_mode(d, 0 if value else 1)
            if not value:
                self._apply("gain", self.value("gain", 0))
        elif key == "ragc":
            lib.rtlsdr_set_agc_mode(d, 1 if value else 0)
        elif key == "direct":
            lib.rtlsdr_set_direct_sampling(d, int(value))
        elif key == "offset":
            lib.rtlsdr_set_offset_tuning(d, 1 if value else 0)
        elif key == "ppm":
            if int(value) != 0 or self._ppm_set:
                lib.rtlsdr_set_freq_correction(d, int(value))   # returns -2 when unchanged: fine
                self._ppm_set = True
        elif key == "biast" and hasattr(lib, "rtlsdr_set_bias_tee"):
            lib.rtlsdr_set_bias_tee(d, 1 if value else 0)
        elif key == "_freq":
            lib.rtlsdr_set_center_freq(d, int(value))
        elif key == "_rate":
            lib.rtlsdr_set_sample_rate(d, int(value))
            lib.rtlsdr_reset_buffer(d)

    _ppm_set = False

    def _do(self, key: str, value):
        if self.running:
            self._cmds.put((key, value))                   # the reader thread applies it
        else:
            self._apply(key, value)

    def set_freq(self, hz: int):
        self.freq = int(min(max(hz, self.freq_range[0]), self.freq_range[1]))
        self._do("_freq", self.freq)

    def set_rate(self, rate: int):
        self.rate = int(rate)
        self._do("_rate", self.rate)

    def set_control(self, key: str, value):
        c = self.control(key)
        if c is not None:
            c.value = value
            self._do(key, value)

    def start(self, cb):
        if self.running:
            return
        self._cb = cb
        self._stop.clear()
        self.running = True
        self._lib.rtlsdr_reset_buffer(self._dev)
        self._th = threading.Thread(target=self._run, daemon=True, name="sdr-rtl")
        self._th.start()

    def _run(self):
        buf = (C.c_ubyte * BLOCK)()
        n = C.c_int(0)
        lib = self._lib
        while not self._stop.is_set():
            while not self._cmds.empty():
                try:
                    self._apply(*self._cmds.get_nowait())
                except Exception:
                    pass
            if lib.rtlsdr_read_sync(self._dev, buf, BLOCK, C.byref(n)) != 0 or n.value <= 0:
                if self._stop.wait(0.05):
                    break
                continue
            raw = np.frombuffer(buf, np.uint8, n.value).astype(np.float32)
            iq = np.empty(n.value // 2, np.complex64)
            iq.real = (raw[0::2] - 127.4) * (1 / 128.0)
            iq.imag = (raw[1::2] - 127.4) * (1 / 128.0)
            if self._cb is not None:
                self._cb(iq)

    def stop(self):
        self._stop.set()
        if self._th is not None:
            self._th.join(1.5)
        self._th = None
        self.running = False
