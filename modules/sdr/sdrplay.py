"""
HAMIOS 6 — SDRplay RSP receivers through the SDRplay API 3.x (sdrplay_api.dll + its service).

Structures follow sdrplay_api*.h of API 3.15 one to one (tests/test_sdr.py checks the sizes the
C compiler gives). Supported: RSP1, RSP1A, RSP1B, RSP2, RSPduo (single tuner), RSPdx, RSPdx-R2.

Gain on an RSP is a reduction: LNA state (0 = most gain) and IF gain reduction 20–59 dB,
or the API's AGC. Rates below 2 MS/s use the API's own decimation (less USB, less CPU).
"""

from __future__ import annotations

import ctypes as C
import threading

import numpy as np

from .devices import Control, Device, DeviceInfo

KIND = "sdrplay"
c_uchar, c_int, c_uint, c_double, c_float, c_ushort = C.c_ubyte, C.c_int, C.c_uint, C.c_double, C.c_float, C.c_ushort

HW = {1: "RSP1", 255: "RSP1A", 2: "RSP2", 3: "RSPduo", 4: "RSPdx", 6: "RSP1B", 7: "RSPdx-R2"}


class DeviceT(C.Structure):
    _fields_ = [("SerNo", C.c_char * 64), ("hwVer", c_uchar), ("tuner", c_int), ("rspDuoMode", c_int),
                ("valid", c_uchar), ("rspDuoSampleFreq", c_double), ("dev", C.c_void_p)]


class FsFreqT(C.Structure):
    _fields_ = [("fsHz", c_double), ("syncUpdate", c_uchar), ("reCal", c_uchar)]


class SyncUpdateT(C.Structure):
    _fields_ = [("sampleNum", c_uint), ("period", c_uint)]


class ResetFlagsT(C.Structure):
    _fields_ = [("resetGainUpdate", c_uchar), ("resetRfUpdate", c_uchar), ("resetFsUpdate", c_uchar)]


class Rsp1aParamsT(C.Structure):
    _fields_ = [("rfNotchEnable", c_uchar), ("rfDabNotchEnable", c_uchar)]


class Rsp2ParamsT(C.Structure):
    _fields_ = [("extRefOutputEn", c_uchar)]


class RspDuoParamsT(C.Structure):
    _fields_ = [("extRefOutputEn", c_int)]


class RspDxParamsT(C.Structure):
    _fields_ = [("hdrEnable", c_uchar), ("biasTEnable", c_uchar), ("antennaSel", c_int),
                ("rfNotchEnable", c_uchar), ("rfDabNotchEnable", c_uchar)]


class DevParamsT(C.Structure):
    _fields_ = [("ppm", c_double), ("fsFreq", FsFreqT), ("syncUpdate", SyncUpdateT), ("resetFlags", ResetFlagsT),
                ("mode", c_int), ("samplesPerPkt", c_uint), ("rsp1aParams", Rsp1aParamsT),
                ("rsp2Params", Rsp2ParamsT), ("rspDuoParams", RspDuoParamsT), ("rspDxParams", RspDxParamsT)]


class GainValuesT(C.Structure):
    _fields_ = [("curr", c_float), ("max", c_float), ("min", c_float)]


class GainT(C.Structure):
    _fields_ = [("gRdB", c_int), ("LNAstate", c_uchar), ("syncUpdate", c_uchar), ("minGr", c_int),
                ("gainVals", GainValuesT)]


class RfFreqT(C.Structure):
    _fields_ = [("rfHz", c_double), ("syncUpdate", c_uchar)]


class DcOffsetTunerT(C.Structure):
    _fields_ = [("dcCal", c_uchar), ("speedUp", c_uchar), ("trackTime", c_int), ("refreshRateTime", c_int)]


class TunerParamsT(C.Structure):
    _fields_ = [("bwType", c_int), ("ifType", c_int), ("loMode", c_int), ("gain", GainT), ("rfFreq", RfFreqT),
                ("dcOffsetTuner", DcOffsetTunerT)]


class DcOffsetT(C.Structure):
    _fields_ = [("DCenable", c_uchar), ("IQenable", c_uchar)]


class DecimationT(C.Structure):
    _fields_ = [("enable", c_uchar), ("decimationFactor", c_uchar), ("wideBandSignal", c_uchar)]


class AgcT(C.Structure):
    _fields_ = [("enable", c_int), ("setPoint_dBfs", c_int), ("attack_ms", c_ushort), ("decay_ms", c_ushort),
                ("decay_delay_ms", c_ushort), ("decay_threshold_dB", c_ushort), ("syncUpdate", c_int)]


class ControlParamsT(C.Structure):
    _fields_ = [("dcOffset", DcOffsetT), ("decimation", DecimationT), ("agc", AgcT), ("adsbMode", c_int)]


class Rsp1aTunerParamsT(C.Structure):
    _fields_ = [("biasTEnable", c_uchar)]


class Rsp2TunerParamsT(C.Structure):
    _fields_ = [("biasTEnable", c_uchar), ("amPortSel", c_int), ("antennaSel", c_int), ("rfNotchEnable", c_uchar)]


class RspDuoResetSlaveFlagsT(C.Structure):
    _fields_ = [("resetGainUpdate", c_uchar), ("resetRfUpdate", c_uchar)]


class RspDuoTunerParamsT(C.Structure):
    _fields_ = [("biasTEnable", c_uchar), ("tuner1AmPortSel", c_int), ("tuner1AmNotchEnable", c_uchar),
                ("rfNotchEnable", c_uchar), ("rfDabNotchEnable", c_uchar), ("resetSlaveFlags", RspDuoResetSlaveFlagsT)]


class RspDxTunerParamsT(C.Structure):
    _fields_ = [("hdrBw", c_int)]


class RxChannelParamsT(C.Structure):
    _fields_ = [("tunerParams", TunerParamsT), ("ctrlParams", ControlParamsT),
                ("rsp1aTunerParams", Rsp1aTunerParamsT), ("rsp2TunerParams", Rsp2TunerParamsT),
                ("rspDuoTunerParams", RspDuoTunerParamsT), ("rspDxTunerParams", RspDxTunerParamsT)]


class DeviceParamsT(C.Structure):
    _fields_ = [("devParams", C.POINTER(DevParamsT)), ("rxChannelA", C.POINTER(RxChannelParamsT)),
                ("rxChannelB", C.POINTER(RxChannelParamsT))]


class StreamCbParamsT(C.Structure):
    _fields_ = [("firstSampleNum", c_uint), ("grChanged", c_int), ("rfChanged", c_int), ("fsChanged", c_int),
                ("numSamples", c_uint)]


STREAM_CB = C.CFUNCTYPE(None, C.POINTER(C.c_short), C.POINTER(C.c_short), C.POINTER(StreamCbParamsT),
                        c_uint, c_uint, C.c_void_p)
EVENT_CB = C.CFUNCTYPE(None, c_int, c_int, C.c_void_p, C.c_void_p)


class CallbackFnsT(C.Structure):
    _fields_ = [("StreamACbFn", STREAM_CB), ("StreamBCbFn", STREAM_CB), ("EventCbFn", EVENT_CB)]


SIZES = {"DeviceT": DeviceT, "DevParamsT": DevParamsT, "RxChannelParamsT": RxChannelParamsT,
         "TunerParamsT": TunerParamsT, "ControlParamsT": ControlParamsT, "CallbackFnsT": CallbackFnsT}

# reasons for update (sdrplay_api_ReasonForUpdateT / Extension1T)
U_FS, U_PPM = 0x1, 0x2
U_RSP1A_BIAS, U_RSP1A_NOTCH, U_RSP1A_DAB = 0x10, 0x20, 0x40
U_RSP2_BIAS, U_RSP2_ANT, U_RSP2_NOTCH = 0x80, 0x200, 0x400
U_GR, U_FRF, U_BW, U_IF, U_DECIM, U_AGC = 0x8000, 0x20000, 0x40000, 0x80000, 0x800000, 0x1000000
U_DUO_BIAS, U_DUO_NOTCH, U_DUO_DAB = 0x08000000, 0x40000000, 0x80000000
X_DX_BIAS, X_DX_ANT, X_DX_NOTCH, X_DX_DAB = 0x2, 0x4, 0x8, 0x10
TUNER_A = 1

# (rate the window offers, ADC rate, decimation, analogue bandwidth kHz)
RATES = [(250_000, 2_000_000, 8, 200), (500_000, 2_000_000, 4, 300), (1_000_000, 2_000_000, 2, 600),
         (2_000_000, 2_000_000, 1, 1536), (5_000_000, 5_000_000, 1, 5000), (6_000_000, 6_000_000, 1, 6000),
         (8_000_000, 8_000_000, 1, 8000)]

_api_lock = threading.Lock()
_api_open = [0]


def _lib():
    from . import libs
    lib = libs.load(KIND)
    if not getattr(lib, "_hamios_typed", False):
        lib.sdrplay_api_ApiVersion.argtypes = [C.POINTER(c_float)]
        lib.sdrplay_api_GetDevices.argtypes = [C.POINTER(DeviceT), C.POINTER(c_uint), c_uint]
        lib.sdrplay_api_SelectDevice.argtypes = [C.POINTER(DeviceT)]
        lib.sdrplay_api_ReleaseDevice.argtypes = [C.POINTER(DeviceT)]
        lib.sdrplay_api_GetDeviceParams.argtypes = [C.c_void_p, C.POINTER(C.POINTER(DeviceParamsT))]
        lib.sdrplay_api_Init.argtypes = [C.c_void_p, C.POINTER(CallbackFnsT), C.c_void_p]
        lib.sdrplay_api_Uninit.argtypes = [C.c_void_p]
        lib.sdrplay_api_Update.argtypes = [C.c_void_p, c_int, c_uint, c_uint]
        lib.sdrplay_api_GetErrorString.restype = C.c_char_p
        lib.sdrplay_api_GetErrorString.argtypes = [c_int]
        lib._hamios_typed = True
    return lib


def _err(lib, code: int) -> str:
    try:
        return (lib.sdrplay_api_GetErrorString(code) or b"").decode("ascii", "replace")
    except Exception:
        return f"error {code}"


def _check(lib, code: int, what: str):
    if code != 0:
        raise RuntimeError(f"SDRplay {what}: {_err(lib, code)}")


def _open_api(lib):
    with _api_lock:
        if _api_open[0] == 0:
            _check(lib, lib.sdrplay_api_Open(), "Open (service running?)")
            v = c_float()
            _check(lib, lib.sdrplay_api_ApiVersion(C.byref(v)), "ApiVersion")
            if v.value < 3.0:
                lib.sdrplay_api_Close()
                raise RuntimeError(f"SDRplay API {v.value:.2f}: version 3 needed")
        _api_open[0] += 1


def _close_api(lib):
    with _api_lock:
        _api_open[0] = max(0, _api_open[0] - 1)
        if _api_open[0] == 0:
            lib.sdrplay_api_Close()


SERVICE = "SDRplayAPIService"


def service_state() -> str:
    """Windows: "running", "stopped" (also starting/stopping), "missing" (not installed) or "" (other OS,
    unknown). Without the running service the API sees no receiver at all — and an RSP shows up in
    Windows as a plain 'SDRplay RSP1' (USB 1DF7:2500) because nobody loaded its firmware."""
    import sys
    if sys.platform != "win32":
        return ""
    import subprocess
    try:
        r = subprocess.run(["sc", "query", SERVICE], capture_output=True, text=True, timeout=3,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        return ""
    out = r.stdout or ""
    if "RUNNING" in out:
        return "running"
    if "STATE" in out:
        return "stopped"
    return "missing" if r.returncode else ""


def start_service() -> bool:
    """Ask Windows to start the SDRplay service; Windows itself asks the user for permission (UAC)."""
    import subprocess
    import sys
    if sys.platform != "win32":
        return False
    try:
        subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command",
                        f"Start-Process sc.exe -ArgumentList 'start {SERVICE}' -Verb RunAs -WindowStyle Hidden -Wait"],
                       timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        return False
    return service_state() == "running"


class ServiceStopped(RuntimeError):
    """The SDRplay API service is not running."""


def enumerate() -> list[DeviceInfo]:                      # noqa: A001 — module API, like the others
    lib = _lib()
    try:
        _open_api(lib)
    except RuntimeError:
        if service_state() == "stopped":
            raise ServiceStopped("service stopped") from None
        raise
    try:
        lib.sdrplay_api_LockDeviceApi()
        devs = (DeviceT * 16)()
        n = c_uint(0)
        try:
            _check(lib, lib.sdrplay_api_GetDevices(devs, C.byref(n), 16), "GetDevices")
        finally:
            lib.sdrplay_api_UnlockDeviceApi()
        out = []
        for i in range(n.value):
            d = devs[i]
            out.append(DeviceInfo(KIND, i, d.SerNo.decode("ascii", "replace"),
                                  "SDRplay " + HW.get(d.hwVer, f"RSP ({d.hwVer})")))
        return out
    finally:
        _close_api(lib)


def lna_states(hw: int, hz: float) -> int:
    """Number of LNA states (sdrplay_api_rsp*.h) at this frequency."""
    mhz = hz / 1e6
    if hw in (255, 6, 3):                                 # RSP1A, RSP1B, RSPduo
        return 7 if mhz < 60 else (9 if mhz >= 1000 else 10)
    if hw in (4, 7):                                      # RSPdx, RSPdx-R2
        if mhz >= 1000:
            return 19
        if mhz >= 420:
            return 21
        if 60 <= mhz < 250:
            return 27
        return 28
    if hw == 2:                                           # RSP2
        return 6 if 420 <= mhz < 1000 else 9
    return 4                                              # RSP1


class Driver(Device):
    kind = KIND
    freq_range = (1_000, 2_000_000_000)
    rates = [r for r, *_ in RATES]

    def __init__(self, info: DeviceInfo):
        super().__init__(info)
        self.name = info.name
        self.rate = 2_000_000
        self.freq = 7_100_000
        self._lib = None
        self._dev = None
        self._params = None
        self._streaming = False
        self._cbs = None
        self.hw = 0

    # ── open / close ──
    def open(self):
        lib = self._lib = _lib()
        _open_api(lib)
        try:
            lib.sdrplay_api_LockDeviceApi()
            devs = (DeviceT * 16)()
            n = c_uint(0)
            try:
                _check(lib, lib.sdrplay_api_GetDevices(devs, C.byref(n), 16), "GetDevices")
                pick = None
                for i in range(n.value):
                    if devs[i].SerNo.decode("ascii", "replace") == self.info.serial or (
                            not self.info.serial and i == self.info.index):
                        pick = devs[i]
                        break
                if pick is None:
                    raise RuntimeError("SDRplay: receiver not found (unplugged?)")
                if pick.hwVer == 3:                      # RSPduo: one tuner
                    pick.tuner = TUNER_A
                    pick.rspDuoMode = 1
                self._dev = DeviceT.from_buffer_copy(pick)
                _check(lib, lib.sdrplay_api_SelectDevice(C.byref(self._dev)), "SelectDevice")
            finally:
                lib.sdrplay_api_UnlockDeviceApi()
            p = C.POINTER(DeviceParamsT)()
            _check(lib, lib.sdrplay_api_GetDeviceParams(self._dev.dev, C.byref(p)), "GetDeviceParams")
            self._params = p
        except Exception:
            self._release()
            raise
        self.hw = self._dev.hwVer
        self._build_controls()
        self._apply_all()

    def _release(self):
        lib = self._lib
        if lib is None:
            return
        if self._dev is not None:
            try:
                lib.sdrplay_api_ReleaseDevice(C.byref(self._dev))
            except Exception:
                pass
            self._dev = None
        _close_api(lib)

    def close(self):
        self.stop()
        self._release()
        self._lib = None

    # ── controls ──
    def _build_controls(self):
        n = lna_states(self.hw, self.freq)
        cs = [Control("lna", "sdr.c.lna", "slider", min(3, n - 1), 0, n - 1, 1, "", tip="sdr.c.lna_tip"),
              Control("ifgr", "sdr.c.ifgr", "slider", 40, 20, 59, 1, "dB", tip="sdr.c.ifgr_tip"),
              Control("agc", "sdr.c.agc", "toggle", True),
              Control("ppm", "sdr.c.ppm", "slider", 0.0, -50, 50, 0.1, "ppm")]
        if self.hw in (4, 7):
            cs.insert(0, Control("antenna", "sdr.c.antenna", "choice", 0, choices=[(0, "A"), (1, "B"), (2, "C")]))
        elif self.hw == 2:
            cs.insert(0, Control("antenna", "sdr.c.antenna", "choice", 5, choices=[(5, "A"), (6, "B")]))
        if self.hw != 1:
            cs.append(Control("notch", "sdr.c.notch", "toggle", False, tip="sdr.c.notch_tip"))
        if self.hw in (255, 6, 3, 4, 7):
            cs.append(Control("dab", "sdr.c.dab", "toggle", False))
        if self.hw != 1:
            cs.append(Control("biast", "sdr.c.biast", "toggle", False, tip="sdr.c.biast_tip"))
        self.controls = cs

    def _upd(self, reason: int, ext: int = 0):
        if self._streaming and self._lib is not None:
            code = self._lib.sdrplay_api_Update(self._dev.dev, TUNER_A, reason, ext)
            if code != 0:
                raise RuntimeError(f"SDRplay Update: {_err(self._lib, code)}")

    def _rx(self):
        return self._params.contents.rxChannelA.contents

    def _devp(self):
        return self._params.contents.devParams.contents if self._params.contents.devParams else None

    def _apply_all(self):
        rx = self._rx()
        rx.tunerParams.ifType = 0                          # zero IF
        rx.tunerParams.loMode = 1
        rx.tunerParams.rfFreq.rfHz = float(self.freq)
        rx.ctrlParams.dcOffset.DCenable = 1
        rx.ctrlParams.dcOffset.IQenable = 1
        self._set_rate_params()
        self._gain_params()
        for key in ("antenna", "notch", "dab", "biast", "ppm"):
            c = self.control(key)
            if c is not None:
                self._ctl_params(key, c.value)

    def _set_rate_params(self):
        r = next((x for x in RATES if x[0] == self.rate), RATES[3])
        self.rate = r[0]
        dp = self._devp()
        if dp is not None:
            dp.fsFreq.fsHz = float(r[1])
        rx = self._rx()
        rx.tunerParams.bwType = r[3]
        rx.ctrlParams.decimation.enable = 1 if r[2] > 1 else 0
        rx.ctrlParams.decimation.decimationFactor = r[2]
        rx.ctrlParams.decimation.wideBandSignal = 0

    def _gain_params(self):
        rx = self._rx()
        n = lna_states(self.hw, self.freq)
        lna = self.control("lna")
        lna.hi = n - 1
        lna.value = int(min(max(0, lna.value), n - 1))
        rx.tunerParams.gain.LNAstate = int(lna.value)
        rx.tunerParams.gain.gRdB = int(self.value("ifgr", 40))
        rx.tunerParams.gain.minGr = 20
        rx.ctrlParams.agc.enable = 2 if self.value("agc", True) else 0     # 50 Hz loop
        rx.ctrlParams.agc.setPoint_dBfs = -30

    def _ctl_params(self, key: str, value) -> tuple[int, int]:
        """Write one control into the parameter structs; returns (reason, ext) for Update."""
        rx, dp, hw = self._rx(), self._devp(), self.hw
        v = int(bool(value)) if key in ("notch", "dab", "biast") else value
        if key == "ppm":
            if dp is not None:
                dp.ppm = float(value)
            return U_PPM, 0
        if key == "antenna":
            if hw in (4, 7) and dp is not None:
                dp.rspDxParams.antennaSel = int(value)
                return 0, X_DX_ANT
            if hw == 2:
                rx.rsp2TunerParams.antennaSel = int(value)
                return U_RSP2_ANT, 0
            return 0, 0
        if hw in (4, 7) and dp is not None:
            field, ext = {"notch": ("rfNotchEnable", X_DX_NOTCH), "dab": ("rfDabNotchEnable", X_DX_DAB),
                          "biast": ("biasTEnable", X_DX_BIAS)}[key]
            setattr(dp.rspDxParams, field, v)
            return 0, ext
        if hw in (255, 6):
            if key == "biast":
                rx.rsp1aTunerParams.biasTEnable = v
                return U_RSP1A_BIAS, 0
            if dp is not None:
                setattr(dp.rsp1aParams, "rfNotchEnable" if key == "notch" else "rfDabNotchEnable", v)
            return (U_RSP1A_NOTCH if key == "notch" else U_RSP1A_DAB), 0
        if hw == 3:
            field, reason = {"notch": ("rfNotchEnable", U_DUO_NOTCH), "dab": ("rfDabNotchEnable", U_DUO_DAB),
                             "biast": ("biasTEnable", U_DUO_BIAS)}[key]
            setattr(rx.rspDuoTunerParams, field, v)
            return reason, 0
        if hw == 2:
            field, reason = {"notch": ("rfNotchEnable", U_RSP2_NOTCH), "biast": ("biasTEnable", U_RSP2_BIAS)}.get(
                key, (None, 0))
            if field:
                setattr(rx.rsp2TunerParams, field, v)
            return reason, 0
        return 0, 0

    # ── public ──
    def set_freq(self, hz: int):
        self.freq = int(min(max(hz, self.freq_range[0]), self.freq_range[1]))
        if self._params is None:
            return
        n_before = self.control("lna").hi
        self._rx().tunerParams.rfFreq.rfHz = float(self.freq)
        self._upd(U_FRF)
        if lna_states(self.hw, self.freq) - 1 != n_before:  # other band: other LNA range
            self._gain_params()
            self._upd(U_GR)

    def set_rate(self, rate: int):
        self.rate = int(rate)
        if self._params is None:
            return
        restart = self._streaming
        cb = self._cb
        if restart:                                         # ADC rate and bandwidth: cleanest with a restart
            self.stop()
        self._set_rate_params()
        if restart:
            self.start(cb)

    def set_control(self, key: str, value):
        c = self.control(key)
        if c is None:
            return
        c.value = value
        if self._params is None:
            return
        if key in ("lna", "ifgr", "agc"):
            self._gain_params()
            self._upd(U_GR | (U_AGC if key == "agc" else 0))
            return
        reason, ext = self._ctl_params(key, value)
        if reason or ext:
            self._upd(reason, ext)

    def start(self, cb):
        if self._streaming:
            return
        self._cb = cb

        self._next_sample = None

        def on_stream(xi, xq, params, n, reset, _ctx):
            if self._cb is None or n == 0:
                return
            # samples the API itself dropped (this callback came too late): the numbering jumps
            first = params.contents.firstSampleNum if params else None
            if first is not None:
                if reset or self._next_sample is None:
                    pass
                elif first != self._next_sample:
                    self.gaps += 1
                self._next_sample = (first + n) & 0xFFFFFFFF
            iq = np.empty(n, np.complex64)                 # as little work as possible here
            iq.real = np.ctypeslib.as_array(xi, shape=(n,))
            iq.imag = np.ctypeslib.as_array(xq, shape=(n,))
            iq *= np.float32(1 / 32768.0)
            self._cb(iq)

        def on_event(ev, _tuner, params, _ctx):
            if ev == 1 and params:                             # PowerOverloadChange: 0 detected, 1 corrected
                kind = C.c_int.from_address(params).value
                self.overload = kind == 0
                if kind == 0:
                    self.overloads += 1
                # the API wants every overload message acknowledged (not from inside its own callback)
                threading.Thread(target=self._ack_overload, daemon=True).start()

        self._cbs = CallbackFnsT(STREAM_CB(on_stream), STREAM_CB(on_stream), EVENT_CB(on_event))
        self._apply_all()
        _check(self._lib, self._lib.sdrplay_api_Init(self._dev.dev, C.byref(self._cbs), None), "Init")
        self._streaming = True
        self.running = True

    def _ack_overload(self):
        try:
            self._upd(0x04000000)                              # sdrplay_api_Update_Ctrl_OverloadMsgAck
        except Exception:
            pass

    def stop(self):
        if self._streaming and self._lib is not None:
            try:
                self._lib.sdrplay_api_Uninit(self._dev.dev)
            except Exception:
                pass
        self._streaming = False
        self.running = False
