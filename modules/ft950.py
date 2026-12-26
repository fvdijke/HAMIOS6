"""
HAMIOS 6 — Yaesu FT-950 front panel over CAT (no Qt here; the window is hud/ft950_window.py).

    Ft950Control   what the panel shows (st) and what every key and knob does
    Ft950Session   the thread that talks to the radio: queued commands first, then polling

The session does not open a port of its own: it borrows the running CAT connection through two
functions, query("AG0;") → "128" | None and send("AG0128;") → bool.

A key or knob changes `st` at once, so the panel reacts immediately. The command then goes to the
radio and the value is read back. Until that answer is in, polled (older) values for the same
setting are ignored; after it, the panel shows what the radio says, also when it refused.

Commands and ranges: FT-950 CAT reference and Hamlib's command table for the FT-950. Not everything
on the front has a command: μ-TUNE, C.S, MENU and GRP have none (see press()).
"""

from __future__ import annotations

import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field

from .cat_status import _GROUP, _WIDTHS, _YAESU_MODES

MODEL_ID = "0310"
F_MIN, F_MAX = 30_000, 56_000_000

# mode names as elsewhere in HAMIOS (cat_status) → MD code
MODE_CODE = {v: k for k, v in _YAESU_MODES.items()}
BANDS = ("1.8", "3.5", "7", "10", "14", "18", "21", "24.5", "28/29", "GEN", "50", "ENT")
BAND_CODE = {"1.8": 0, "3.5": 1, "7": 3, "10": 4, "14": 5, "18": 6, "21": 7, "24.5": 8, "28/29": 9,
             "50": 10, "GEN": 11}
ENTRY_KEY = dict(zip(BANDS, "123456789.0"))                   # the red figures on the band keys
BAND_START = (1_840_000, 3_700_000, 7_100_000, 10_120_000, 14_200_000, 18_130_000, 21_300_000,
              24_950_000, 28_500_000, 50_150_000)             # VFO-B with [BAND] on
GROUP_START = (1, 20, 40, 60, 80, 100)                        # memory groups; 100 = P1L
METERS = {0: "COMP", 1: "ALC", 3: "SWR", 4: "ID", 5: "VDD"}   # MS code → name
MENU_LAST = 118                                               # highest menu number (EX)
METER_ORDER = (1, 3, 0, 4, 5)
METER_READ = {0: "RM3;", 1: "RM4;", 3: "RM6;", 4: "RM7;", 5: "RM8;"}
SWEEP = 300                                                   # degrees from 0 to 10 on a level knob
TX_KEYS = ("MOX", "VOX")                                      # can put the transmitter on the air
HOLD_KEYS = ("POWER", "TUNE", "AGC", "NB", "A>M")             # do something else (or only) when held
MOMENTARY = ("TXW",)                                          # on while pressed

DEFAULTS = dict(
    on=False, freq=0, freq_b=0, mode="", vfo_mem=0, mem=0, offset=0, rx_clar=False, tx_clar=False,
    fr=0, ft=0, ant=1, att=0, ipo=0, rflt=0, agc=4, nb=0, nar=False, dnr=False, dnf=False,
    tuner=0, vox=False, mox=False, moni=False, proc=0, spot=False, bkin=False, keyer=False, txw=False,
    fast=False, lock=False, meter=1, mic=0, speed=20, monl=0, sql=0, af=0, rf=255,
    shift=0, width=0, cont=False, cont_f=1500, notch=False, notch_f=1000,
    tx=0, s=0, po=0, tx_meter=0,
)


# ── reading ──────────────────────────────────────────────────────────────────
def _i(v: str) -> int:
    return int(v)


def _last(v: str) -> int:
    return int(v[-1])


def _flag(v: str) -> bool:
    return int(v) != 0


def _parse_if(v: str) -> dict:
    """IF answer: channel (3), VFO-A (8), clarifier (sign + 4), RX CLAR, TX CLAR, mode, VFO/memory."""
    m = re.match(r"(\d{3})(\d{8})([+-]\d{4})(\d)(\d)([0-9A-D])(\d)", v)
    if not m:
        raise ValueError(v)
    ch, f, off, rx, tx, md, vm = m.groups()
    return {"mem": int(ch), "freq": int(f), "offset": int(off), "rx_clar": rx == "1", "tx_clar": tx == "1",
            "mode": _YAESU_MODES.get(md, ""), "vfo_mem": int(vm)}


def _parse_cont_f(v: str) -> int:
    """Contour frequency: some firmware counts in Hz (4 figures), the book in steps of 100 Hz (01-30)."""
    return int(v) * (100 if len(v) <= 3 else 1)


# read command → (key, conversion), or a function that gives several keys
READS = {
    "IF;": _parse_if,
    "FB;": ("freq_b", _i), "FR;": ("fr", _last), "FT;": ("ft", _last), "SM0;": ("s", _i), "TX;": ("tx", _last),
    "AN0;": ("ant", lambda v: int(v[0])), "RA0;": ("att", _last), "PA0;": ("ipo", _last),
    "RF0;": ("rflt", _last), "GT0;": ("agc", _last), "NB0;": ("nb", _last), "NA0;": ("nar", _flag),
    "NR0;": ("dnr", _flag), "BC0;": ("dnf", _flag), "AC;": ("tuner", _last), "VX;": ("vox", _flag),
    "MX;": ("mox", _flag), "ML0;": ("moni", _flag), "PR;": ("proc", _last), "CS;": ("spot", _flag),
    "BI;": ("bkin", _flag), "KR;": ("keyer", _flag), "TS;": ("txw", _flag), "FS;": ("fast", _flag),
    "LK;": ("lock", _flag), "MS;": ("meter", _last), "MG;": ("mic", _i), "KS;": ("speed", _i),
    "ML1;": ("monl", _i), "SQ0;": ("sql", _i), "AG0;": ("af", _i), "RG0;": ("rf", _i),
    "IS0;": ("shift", _i), "SH0;": ("width", _i), "CO00;": lambda a: {"cont": _flag(a), "cont_n0": len(a)},
    "CO01;": lambda a: {"cont_f": _parse_cont_f(a), "cont_n1": len(a)},
    "BP00;": ("notch", _flag), "BP01;": ("notch_f", lambda v: int(v) * 10),
    "RM5;": ("po", _i),
}
KEY_READ = {v[0]: c for c, v in READS.items() if isinstance(v, tuple)}
KEY_READ.update(cont="CO00;", cont_f="CO01;")
KEY_READ.update({k: "IF;" for k in ("mem", "freq", "offset", "rx_clar", "tx_clar", "mode", "vfo_mem")})
FAST = ("IF;", "TX;", "SM0;")                                  # every round
SLOW = tuple(c for c in READS if c not in FAST and c != "RM5;")   # a few per round


def parse(cmd: str, answer: str | None) -> dict:
    """Answer (text after the echoed command) → {key: value}; {} when it makes no sense."""
    if answer is None:
        return {}
    if cmd in METER_READ.values():
        return {"tx_meter": int(answer)} if answer.isdigit() else {}
    how = READS.get(cmd)
    try:
        return how(answer) if callable(how) else {how[0]: how[1](answer)}
    except (ValueError, IndexError, TypeError):
        return {}


# ── commands ─────────────────────────────────────────────────────────────────
@dataclass
class Command:
    slot: str                                   # a newer command with the same slot replaces a waiting one
    cmds: list[str]
    expect: dict = field(default_factory=dict)  # what the read-back should say
    reads: tuple = ()                           # what to read back
    keys: dict = field(default_factory=dict)    # key → number of the change (see Ft950Control.apply)
    gap: float = 0.0                            # pause between the commands (PS)


class Ft950Control:
    """State and behaviour of the panel. put(Command) hands a command to the session."""

    def __init__(self, put, notice=lambda key, **kw: None):
        self.st = dict(DEFAULTS)
        self.sel = "shift"                      # what the SELECT knob does: shift/width/cont/notch
        self.sub = ""                           # what the VFO-B knob does: ""/band/mhz/mch
        self.entry: str | None = None           # frequency being typed after [ENT]
        self.allow_tx = False                   # window switch: without it nothing here transmits
        self.mox_by_us = False
        self._put = put
        self._notice = notice
        self._n = 0
        self._pending: dict[str, int] = {}
        self._cont_n = {"cont_n0": 4, "cont_n1": 4}     # figures the radio uses in CO00 / CO01
        self._rest: dict[str, float] = {}

    # from the session ----------------------------------------------------------
    def apply(self, values: dict, cmd: Command | None = None):
        """Values from the radio. cmd: this is the read-back of that command."""
        if cmd is not None:
            for k, n in cmd.keys.items():
                if self._pending.get(k) == n:
                    del self._pending[k]
            wrong = [k for k, v in cmd.expect.items()
                     if k in values and k not in self._pending and values[k] != v]
            if wrong:
                self._notice("refused", what=", ".join(cmd.cmds))
            elif cmd.expect and not any(k in values for k in cmd.expect):
                self._notice("no_answer", what=", ".join(cmd.cmds))
        for k, v in values.items():
            if k in self._cont_n:
                self._cont_n[k] = v
            elif k not in self._pending:
                self.st[k] = v

    def lost(self):
        """Radio off or not answering."""
        self._pending.clear()
        self.st["on"] = False
        self.st["tx"] = 0
        self.entry = None

    # to the radio --------------------------------------------------------------
    def _set(self, cmd: str | list[str], slot: str = "", reads: tuple = (), **new):
        self._n += 1
        for k, v in new.items():
            self.st[k] = v
            self._pending[k] = self._n
        cmds = [cmd] if isinstance(cmd, str) else list(cmd)
        rd = tuple(dict.fromkeys([KEY_READ[k] for k in new] + list(reads)))
        self._put(Command(slot or f"#{self._n}", cmds, dict(new), rd, {k: self._n for k in new}))

    def _do(self, cmd: str, *reads: str):
        """A command whose result is only known afterwards (V/M, QMB, band …)."""
        self._set(cmd, reads=reads or ("IF;", "FB;"))

    def _toggle(self, key: str, fmt: str):
        v = not self.st[key]
        self._set(fmt.format(int(v)), **{key: v})

    # keys ------------------------------------------------------------------------
    def tx_blocked(self) -> bool:
        if self.allow_tx:
            return False
        self._notice("tx_locked")
        return True

    def press(self, name: str):
        """Short press."""
        st = self.st
        if not st["on"]:
            if name == "POWER":
                self.power_on()
            return
        if name in BANDS:
            return self._band_key(name)
        toggles = {"MONI": ("moni", "ML000{}"), "SPOT": ("spot", "CS{}"), "BK-IN": ("bkin", "BI{}"),
                   "KEYER": ("keyer", "KR{}"), "NAR": ("nar", "NA0{}"), "FAST": ("fast", "FS{}"),
                   "LOCK": ("lock", "LK{}"), "RX CLAR": ("rx_clar", "RT{}"), "TX CLAR": ("tx_clar", "XT{}")}
        if name in toggles:
            key, fmt = toggles[name]
            return self._toggle(key, fmt + ";")
        actions = {"A>B": ("AB;",), "A<>B": ("SV;",), "V/M": ("VM;",), "M>A": ("MA;",), "STO": ("QI;",),
                   "RCL": ("QR;",)}
        if name in actions:
            return self._do(*actions[name])
        if name == "POWER":
            self._notice("hold_power")
        elif name == "A>M":
            self._notice("hold_store")
        elif name == "ANT 1-2":
            v = 2 if st["ant"] == 1 else 1
            self._set(f"AN0{v};", ant=v)
        elif name == "TUNE":
            v = 0 if st["tuner"] else 1
            self._set(f"AC00{v};", tuner=v)
        elif name == "MOX":
            self.set_mox(not (st["mox"] or st["tx"]))
        elif name == "VOX":
            if st["vox"] or not self.tx_blocked():
                self._toggle("vox", "VX{};")
        elif name == "PROC":                                   # off → mic EQ → EQ + processor
            v = {0: 2, 2: 1}.get(st["proc"], 0)
            self._set(f"PR{v};", proc=v)
        elif name == "AGC":
            v = {4: 1, 5: 1, 6: 1, 1: 2, 2: 3, 3: 4}.get(st["agc"], 4)
            self._set(f"GT0{v};", reads=("GT0;",))             # AUTO answers 4, 5 or 6
            st["agc"] = v
        elif name == "METER":
            i = METER_ORDER.index(st["meter"]) if st["meter"] in METER_ORDER else -1
            v = METER_ORDER[(i + 1) % len(METER_ORDER)]
            self._set(f"MS{v};", meter=v)
        elif name == "ATT":
            v = (st["att"] + 1) % 4
            self._set(f"RA0{v};", att=v)
        elif name == "IPO":
            v = {1: 2, 2: 0}.get(st["ipo"], 1)                 # AMP 1 → AMP 2 → IPO on
            self._set(f"PA0{v};", ipo=v)
        elif name == "R.FLT":
            v = {3: 2, 2: 1, 1: 0}.get(st["rflt"], 3)          # AUTO → 3 → 6 → 15 kHz
            self._set(f"RF0{v};", reads=("RF0;",))
            st["rflt"] = v
        elif name == "NB":
            v = 0 if st["nb"] else 1
            self._set(f"NB0{v};", nb=v)
        elif name in ("SHIFT", "WIDTH", "CONT", "NOTCH"):
            self._select(name.lower())
        elif name in ("\u00b5-TUNE", "C.S", "MENU"):
            self._notice("no_cat", what=name)
        elif name == "CLEAR":
            self._set("IS0+0000;", "IS", shift=0)
            self._set("SH000;", "SH", width=0)
            self._cont(False)
            self._notch(False)
        elif name == "CLAR CLEAR":
            self._set("RC;", "CLAR", offset=0)
        elif name == "A RX":
            self._set("FR0;", fr=0)
        elif name == "B RX":
            self._set("FR4;", fr=4)
        elif name == "A TX":
            self._set("FT2;", ft=0)
        elif name == "B TX":
            self._set("FT3;", ft=1)
        elif name == "SPLIT":                                  # transmit on the other VFO
            v = 0 if st["ft"] else 1
            self._set(f"FT{v + 2};", ft=v)
        elif name in ("SSB", "CW", "AM/FM", "RTTY/PKT"):
            self._mode_key(name)
        elif name in ("BAND", "MHz", "MCH"):
            k = name.lower()
            self.sub = "" if self.sub == k else k
        elif name == "GRP":                                    # no command: first channel of the next group
            ch = next((g for g in GROUP_START if g > st["mem"]), GROUP_START[0])
            self._set(f"MC{ch:03d};", "MC", mem=ch)

    def hold(self, name: str):
        """Held for a second."""
        if not self.st["on"]:
            return self.press(name)
        if name == "POWER":
            self.set_mox(False)
            self._put(Command("PS", ["PS0;"]))
        elif name == "TUNE":
            if not self.tx_blocked():                          # the tuner transmits a carrier
                self._set("AC002;", reads=("AC;",))
                self.st["tuner"] = 2
        elif name == "AGC":
            self._set("GT00;", agc=0)
        elif name == "NB":
            self._set("NB02;", nb=2)
        elif name == "A>M":
            self._do("AM;")
            self._notice("stored", ch=self.st["mem"])

    def momentary(self, name: str, on: bool):
        if name == "TXW" and self.st["on"]:
            self._set(f"TS{int(on)};", txw=on)

    def power_on(self):
        """The radio wakes up on the first characters; the command itself has to follow 1–2 s later."""
        self._put(Command("PS", ["PS1;", "PS1;"], gap=1.3))
        self._notice("power_on")

    def set_mox(self, on: bool):
        if on and self.tx_blocked():
            return
        if not on and not (self.st["mox"] or self.st["tx"] or self.mox_by_us):
            return
        self.mox_by_us = on
        self._set(f"MX{int(on)};", "MX", reads=("TX;",), mox=on)

    def _mode_key(self, name: str):
        m = self.st["mode"]
        if name == "SSB":
            new = {"USB": "LSB", "LSB": "USB"}.get(m) or ("LSB" if self.st["freq"] < 10_000_000 else "USB")
        else:
            row = {"CW": ("CW", "CW-R"), "AM/FM": ("AM", "FM"),
                   "RTTY/PKT": ("RTTY-L", "DATA-L", "DATA-U", "DATA-FM")}[name]
            new = row[(row.index(m) + 1) % len(row)] if m in row else row[0]
        self._set(f"MD0{MODE_CODE[new]};", "MD", mode=new)

    def _band_key(self, name: str):
        if name == "ENT":
            if self.entry is None:
                self.entry = ""
                return
            txt, self.entry = self.entry, None
            hz = entry_hz(txt)
            if hz:
                self.tune(hz)
            elif txt:
                self._notice("bad_entry", what=txt)
            return
        if self.entry is not None:
            ch = ENTRY_KEY[name]
            if len(self.entry) < 9 and not (ch == "." and "." in self.entry):
                self.entry += ch
            return
        self._do(f"BS{BAND_CODE[name]:02d};", "IF;")

    # filter group -------------------------------------------------------------------
    def _select(self, k: str):
        if k in ("cont", "notch"):
            on = not self.st[k] if self.sel == k else True
            if on != self.st[k]:
                (self._cont if k == "cont" else self._notch)(on)
        self.sel = k

    def _cont(self, on: bool):
        self._set(f"CO00{int(on):0{self._cont_n['cont_n0']}d};", "CO00", cont=on)

    def _notch(self, on: bool):
        self._set(f"BP00{int(on):03d};", "BP00", notch=on)

    def width_steps(self) -> list[int]:
        """Usable width numbers (SH) in this mode; [0] when the width is fixed (AM, FM)."""
        grp = _GROUP.get(self.st["mode"])
        if not grp:
            return [0]
        return [0] + [i for i, w in enumerate(_WIDTHS[MODEL_ID][grp][0]) if w]

    def width_hz(self) -> int | None:
        grp = _GROUP.get(self.st["mode"])
        if not grp:
            return None
        widths, defaults = _WIDTHS[MODEL_ID][grp]
        i = self.st["width"]
        return widths[i] if 0 < i < len(widths) and widths[i] else defaults[1 if self.st["nar"] else 0]

    # knobs ---------------------------------------------------------------------------
    def _steps(self, knob: str, deg: float, per: float) -> int:
        r = self._rest.get(knob, 0.0) + deg
        n = int(r / per)
        self._rest[knob] = r - n * per
        return n

    def tune(self, hz: int):
        hz = max(F_MIN, min(F_MAX, int(hz)))
        self._set(f"FA{hz:08d};", "FA", freq=hz)

    def turn(self, knob: str, deg: float) -> bool:
        """Turn a knob; False when it does not move (lock, radio off)."""
        st = self.st
        if not st["on"]:
            return False
        if knob == "DIAL":
            if st["lock"]:
                return False
            n = self._steps(knob, deg, 1.8)                    # 200 steps a turn
            if n:
                step = 100 if st["fast"] else 10
                self.tune(st["freq"] // step * step + n * step)
        elif knob in LEVELS:
            key, fmt, lo, hi, per = LEVELS[knob]
            n = self._steps(knob, deg, per)
            v = max(lo, min(hi, st[key] + n))
            if v != st[key]:
                self._set(fmt.format(v), knob, **{key: v})
        elif knob == "SELECT":
            self._turn_select(deg)
        elif knob == "SUB":
            self._turn_sub(deg)
        return True

    def _turn_select(self, deg: float):
        st, n = self.st, self._steps("SELECT", deg, 9)
        if not n:
            return
        if self.sel == "shift":
            v = max(-1000, min(1000, st["shift"] + 20 * n))
            self._set(f"IS0{v:+05d};", "IS", shift=v)
        elif self.sel == "width":
            steps = self.width_steps()
            i = steps.index(st["width"]) if st["width"] in steps else 0
            v = steps[max(0, min(len(steps) - 1, i + n))]
            if v != st["width"]:
                self._set(f"SH0{v:02d};", "SH", width=v)
        elif self.sel == "notch":
            v = max(10, min(3000, st["notch_f"] + 10 * n))
            self._set(f"BP01{v // 10:03d};", "BP01", notch_f=v)
        elif self.sel == "cont":
            v = max(100, min(3000, (st["cont_f"] // 100 + n) * 100))
            w = self._cont_n["cont_n1"]
            txt = f"{v if w > 3 else v // 100:0{w}d}"
            self._set(f"CO01{txt};", "CO01", cont_f=v)

    def _turn_sub(self, deg: float):
        st, n = self.st, self._steps("SUB", deg, 9)
        if not n:
            return
        if self.sub == "mch":
            v = (st["mem"] + n) % 118
            self._set(f"MC{v:03d};", "MC", mem=v)
        elif st["rx_clar"] or st["tx_clar"]:
            v = max(-9999, min(9999, st["offset"] + 10 * n))
            cmds = ["RC;"] + ([f"{'RU' if v > 0 else 'RD'}{abs(v):04d};"] if v else [])
            self._set(cmds, "CLAR", offset=v)                  # clear first: then up/down is absolute
        else:
            b = st["freq_b"]
            if self.sub == "band":
                i = min(range(len(BAND_START)), key=lambda k: abs(BAND_START[k] - b))
                v = BAND_START[(i + (1 if n > 0 else -1)) % len(BAND_START)]
            else:
                v = b + n * (1_000_000 if self.sub == "mhz" else 100 if st["fast"] else 10)
            v = max(F_MIN, min(F_MAX, v))
            self._set(f"FB{v:08d};", "FB", freq_b=v)

    def set_level(self, knob: str, v: int):
        key, fmt, lo, hi, _per = LEVELS[knob]
        v = max(lo, min(hi, int(v)))
        self._set(fmt.format(v), knob, **{key: v})

    def level(self, knob: str) -> float:
        """0…1, for the pointer."""
        key, _fmt, lo, hi, _per = LEVELS[knob]
        return max(0.0, min(1.0, (self.st[key] - lo) / (hi - lo)))


#        key, command, lowest, highest, degrees a step (the scale runs over SWEEP)
LEVELS = {
    "MIC GAIN": ("mic", "MG{:03d};", 0, 255, SWEEP / 255),
    "SPEED": ("speed", "KS{:03d};", 4, 60, SWEEP / 56),
    "MONI LEVEL": ("monl", "ML1{:03d};", 1, 255, SWEEP / 254),
    "SQL": ("sql", "SQ0{:03d};", 0, 255, SWEEP / 255),
    "AF GAIN": ("af", "AG0{:03d};", 0, 255, SWEEP / 255),
    "RF GAIN": ("rf", "RG0{:03d};", 0, 255, SWEEP / 255),
}


def entry_hz(txt: str) -> int | None:
    """Typed frequency → Hz: '14.195' = MHz, '7' = MHz, '7074' = kHz; None outside 30 kHz – 56 MHz."""
    try:
        v = float(txt)
    except ValueError:
        return None
    hz = round(v * (1e6 if v <= 56 else 1e3))
    return hz if F_MIN <= hz <= F_MAX else None


# ── the thread ────────────────────────────────────────────────────────────────
class Ft950Session:
    """query/send: the running CAT connection. emit(kind, data): called from the thread with
    ("model", id | None) · ("values", dict) · ("done", (Command, dict)) · ("online", bool)."""

    SLOW_PER_ROUND = 3
    MISSES = 3                                  # silent rounds before the radio counts as off

    def __init__(self, query, send, emit):
        self._query, self._send, self._emit = query, send, emit
        self._cv = threading.Condition()
        self._queue: OrderedDict[str, Command] = OrderedDict()
        self._asks: list = []
        self._run = False
        self._thread: threading.Thread | None = None
        self._ok = False                        # an FT-950 answered: only then anything is sent
        self.online = False

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._run = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="ft950")
        self._thread.start()

    def stop(self, last: str = "", timeout: float = 1.0):
        """End the thread; `last` still goes out first (MX0; to stop transmitting)."""
        with self._cv:
            self._queue.clear()
            if last:
                self._queue["last"] = Command("last", [last])
            self._run = False
            self._cv.notify()
        if self._thread is not None:
            self._thread.join(timeout)

    def put(self, cmd: Command):
        with self._cv:
            self._queue[cmd.slot] = cmd         # same slot: keeps its place, gets the newest value
            self._cv.notify()

    def ask(self, cmds: list[str], read: str, cb):
        """Send cmds, then query `read` and call cb(answer) from the thread (menu window)."""
        with self._cv:
            self._asks.append((cmds, read, cb))
            self._cv.notify()

    # -----------------------------------------------------------------------------
    def _q(self, cmd: str) -> str | None:
        try:
            return self._query(cmd)
        except Exception:                       # port gone: the CAT controller reconnects
            return None

    def _s(self, cmd: str) -> bool:
        try:
            return bool(self._send(cmd))
        except Exception:
            return False

    def _loop(self):
        misses, slow = 0, 0
        while True:
            self._work()
            if not self._run:
                return
            if not self._ok or not self.online:
                mid = self._q("ID;")
                self._ok = mid is not None and mid[-4:] == MODEL_ID
                if mid is not None and not self._ok:
                    self._emit("model", mid)
                if not self._ok:
                    self._wait(1.0)
                    continue
                self._emit("model", MODEL_ID)
                first = self._read(FAST + SLOW)
                if "freq" not in first:
                    self._wait(0.5)
                    continue
                self._emit("values", first)
                self._go(True)                  # keys and knobs only work from what the radio really has
                misses = 0
            vals = self._read(FAST)
            if vals:
                misses = 0
            else:
                misses += 1
                if misses >= self.MISSES:
                    self._go(False)
                continue
            if vals.get("tx"):
                ms = getattr(self, "meter", 1)
                vals.update(self._read(("RM5;", METER_READ.get(ms, "RM4;"))))
            pick = [SLOW[(slow + i) % len(SLOW)] for i in range(self.SLOW_PER_ROUND)]
            slow = (slow + self.SLOW_PER_ROUND) % len(SLOW)
            vals.update(self._read(pick))
            if "meter" in vals:
                self.meter = vals["meter"]
            self._emit("values", vals)
            self._wait(0.04)

    def _go(self, on: bool):
        if on != self.online:
            self.online = on
            self._emit("online", on)

    def _read(self, cmds) -> dict:
        out = {}
        for c in cmds:
            if self._queue and out:             # a key was pressed: that goes first
                break
            out.update(parse(c, self._q(c)))
            time.sleep(0.002)                   # let the other CAT users have the port
        return out

    def _wait(self, s: float):
        with self._cv:
            if self._run and not self._queue and not self._asks:
                self._cv.wait(s)

    def _work(self):
        """Everything that waits, oldest first."""
        while True:
            with self._cv:
                cmd = self._queue.popitem(last=False)[1] if self._queue else None
                ask = self._asks.pop(0) if cmd is None and self._asks else None
            if cmd is None and ask is None:
                return
            if ask is not None:
                cmds, read, cb = ask
                for c in cmds if self._ok else ():
                    self._s(c)
                cb(self._q(read) if self._ok else None)
                continue
            if not self._ok and cmd.slot != "PS":
                continue                        # unknown radio: send nothing
            for i, c in enumerate(cmd.cmds):
                if i and cmd.gap:
                    time.sleep(cmd.gap)
                self._s(c)
            if cmd.slot in ("PS", "last"):
                continue
            with self._cv:
                newer = cmd.slot in self._queue
            vals = {}
            if not newer:                       # a turning knob: only read back the last value
                for c in cmd.reads:
                    a = self._q(c)
                    if a is None:               # a late "?;" or a slow answer: once more
                        a = self._q(c)
                    vals.update(parse(c, a))
                self._emit("done", (cmd, vals))
