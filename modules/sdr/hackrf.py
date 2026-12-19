"""
HAMIOS 6 — HackRF One through libhackrf (hackrf.dll).

8-bit IQ, 1 MHz – 6 GHz, 2–20 MS/s (HAMIOS offers 2, 4, 8 and 10). Gain: LNA 0–40 dB in
steps of 8, VGA 0–62 dB in steps of 2, the RF amplifier (+14 dB) and antenna power.
libhackrf calls back from its own USB thread; the samples are copied out at once.
"""

from __future__ import annotations

import ctypes as C
import threading

import numpy as np

from .devices import Control, Device, DeviceInfo

KIND = "hackrf"


class DeviceList(C.Structure):
    _fields_ = [("serial_numbers", C.POINTER(C.c_char_p)), ("usb_board_ids", C.POINTER(C.c_int)),
                ("usb_device_index", C.POINTER(C.c_int)), ("devicecount", C.c_int),
                ("usb_devices", C.POINTER(C.c_void_p)), ("usb_devicecount", C.c_int)]


class Transfer(C.Structure):
    _fields_ = [("device", C.c_void_p), ("buffer", C.POINTER(C.c_ubyte)), ("buffer_length", C.c_int),
                ("valid_length", C.c_int), ("rx_ctx", C.c_void_p), ("tx_ctx", C.c_void_p)]


RX_CB = C.CFUNCTYPE(C.c_int, C.POINTER(Transfer))
_init_lock = threading.Lock()
_inited = [0]


def _lib():
    from . import libs
    lib = libs.load(KIND)
    if not getattr(lib, "_hamios_typed", False):
        lib.hackrf_device_list.restype = C.POINTER(DeviceList)
        lib.hackrf_device_list_free.argtypes = [C.POINTER(DeviceList)]
        lib.hackrf_device_list_open.argtypes = [C.POINTER(DeviceList), C.c_int, C.POINTER(C.c_void_p)]
        lib.hackrf_close.argtypes = [C.c_void_p]
        lib.hackrf_set_sample_rate.argtypes = [C.c_void_p, C.c_double]
        lib.hackrf_set_freq.argtypes = [C.c_void_p, C.c_uint64]
        lib.hackrf_set_lna_gain.argtypes = [C.c_void_p, C.c_uint32]
        lib.hackrf_set_vga_gain.argtypes = [C.c_void_p, C.c_uint32]
        lib.hackrf_set_amp_enable.argtypes = [C.c_void_p, C.c_uint8]
        lib.hackrf_set_antenna_enable.argtypes = [C.c_void_p, C.c_uint8]
        lib.hackrf_set_baseband_filter_bandwidth.argtypes = [C.c_void_p, C.c_uint32]
        lib.hackrf_compute_baseband_filter_bw.argtypes = [C.c_uint32]
        lib.hackrf_compute_baseband_filter_bw.restype = C.c_uint32
        lib.hackrf_start_rx.argtypes = [C.c_void_p, RX_CB, C.c_void_p]
        lib.hackrf_stop_rx.argtypes = [C.c_void_p]
        lib.hackrf_error_name.restype = C.c_char_p
        lib.hackrf_error_name.argtypes = [C.c_int]
        lib._hamios_typed = True
    return lib


def _check(lib, code: int, what: str):
    if code != 0:
        name = (lib.hackrf_error_name(code) or b"").decode("ascii", "replace")
        raise RuntimeError(f"HackRF {what}: {name or code}")


def _init(lib):
    with _init_lock:
        if _inited[0] == 0:
            _check(lib, lib.hackrf_init(), "init")
        _inited[0] += 1


def _exit(lib):
    with _init_lock:
        _inited[0] = max(0, _inited[0] - 1)
        if _inited[0] == 0:
            lib.hackrf_exit()


def enumerate() -> list[DeviceInfo]:                      # noqa: A001
    lib = _lib()
    _init(lib)
    try:
        lst = lib.hackrf_device_list()
        if not lst:
            return []
        try:
            out = []
            for i in range(lst.contents.devicecount):
                sn = lst.contents.serial_numbers[i]
                sn = sn.decode("ascii", "replace").lstrip("0") if sn else ""
                out.append(DeviceInfo(KIND, i, sn[-8:] if sn else "", "HackRF One"))
            return out
        finally:
            lib.hackrf_device_list_free(lst)
    finally:
        _exit(lib)


class Driver(Device):
    kind = KIND
    name = "HackRF One"
    freq_range = (1_000_000, 6_000_000_000)
    rates = [2_000_000, 4_000_000, 8_000_000, 10_000_000]

    def __init__(self, info: DeviceInfo):
        super().__init__(info)
        self.rate = 2_000_000
        self.freq = 100_000_000
        self._lib = None
        self._dev = C.c_void_p()
        self._rx_cb = None
        self.controls = [
            Control("lna", "sdr.c.hlna", "slider", 24, 0, 40, 8, "dB", tip="sdr.c.hlna_tip"),
            Control("vga", "sdr.c.vga", "slider", 30, 0, 62, 2, "dB", tip="sdr.c.vga_tip"),
            Control("amp", "sdr.c.amp", "toggle", False, tip="sdr.c.amp_tip"),
            Control("antpwr", "sdr.c.antpwr", "toggle", False, tip="sdr.c.biast_tip"),
        ]

    def open(self):
        lib = self._lib = _lib()
        _init(lib)
        lst = lib.hackrf_device_list()
        try:
            if not lst or lst.contents.devicecount <= self.info.index:
                raise RuntimeError("HackRF: receiver not found (unplugged?)")
            _check(lib, lib.hackrf_device_list_open(lst, self.info.index, C.byref(self._dev)), "open")
        except Exception:
            if lst:
                lib.hackrf_device_list_free(lst)
            _exit(lib)
            raise
        lib.hackrf_device_list_free(lst)
        self._apply_rate()
        _check(lib, lib.hackrf_set_freq(self._dev, int(self.freq)), "set_freq")
        for c in self.controls:
            self._apply(c.key, c.value)

    def close(self):
        self.stop()
        if self._lib is not None and self._dev:
            self._lib.hackrf_close(self._dev)
            self._dev = C.c_void_p()
            _exit(self._lib)
        self._lib = None

    def _apply_rate(self):
        lib = self._lib
        _check(lib, lib.hackrf_set_sample_rate(self._dev, float(self.rate)), "set_sample_rate")
        bw = lib.hackrf_compute_baseband_filter_bw(int(self.rate * 0.75))
        lib.hackrf_set_baseband_filter_bandwidth(self._dev, bw)

    def _apply(self, key: str, value):
        lib = self._lib
        if lib is None or not self._dev:
            return
        if key == "lna":
            lib.hackrf_set_lna_gain(self._dev, int(value) // 8 * 8)
        elif key == "vga":
            lib.hackrf_set_vga_gain(self._dev, int(value) // 2 * 2)
        elif key == "amp":
            lib.hackrf_set_amp_enable(self._dev, 1 if value else 0)
        elif key == "antpwr":
            lib.hackrf_set_antenna_enable(self._dev, 1 if value else 0)

    def set_freq(self, hz: int):
        self.freq = int(min(max(hz, self.freq_range[0]), self.freq_range[1]))
        if self._lib is not None and self._dev:
            self._lib.hackrf_set_freq(self._dev, self.freq)

    def set_rate(self, rate: int):
        self.rate = int(rate)
        if self._lib is not None and self._dev:
            self._apply_rate()

    def set_control(self, key: str, value):
        c = self.control(key)
        if c is not None:
            c.value = value
            self._apply(key, value)

    def start(self, cb):
        if self.running:
            return
        self._cb = cb

        def on_rx(tr):
            t = tr.contents
            n = t.valid_length
            if n <= 0 or self._cb is None:
                return 0
            raw = np.ctypeslib.as_array(t.buffer, shape=(n,)).view(np.int8).astype(np.float32)
            iq = np.empty(n // 2, np.complex64)
            iq.real = raw[0::2] * (1 / 128.0)
            iq.imag = raw[1::2] * (1 / 128.0)
            self._cb(iq)
            return 0

        self._rx_cb = RX_CB(on_rx)
        _check(self._lib, self._lib.hackrf_start_rx(self._dev, self._rx_cb, None), "start_rx")
        self.running = True

    def stop(self):
        if self.running and self._lib is not None and self._dev:
            self._lib.hackrf_stop_rx(self._dev)
        self.running = False
