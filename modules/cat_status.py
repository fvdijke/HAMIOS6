"""
HAMIOS 6 — everything the radio can tell over CAT, per category (Console › Radio info).

    read_yaesu(query)  — Yaesu FT-950/2000/DX/3000/5000 and FT-991/710/DX10/DX101 (the "new" CAT set)
    read_hamlib(cmd)   — any radio through rigctld (Hamlib levels and functions)

query(cmd) sends one Yaesu read command ("AG0;") and gives the text after the echoed command
("128"), or None when the radio does not know it. cmd(line) sends one rigctld line and gives
its reply. The result is a list of (category, [(label, value), …]); what the radio does not
answer is left out, so every radio shows only what it really has.
"""

from __future__ import annotations

CATEGORIES = ("rx", "gain", "noise", "tx", "cw", "fm", "meters", "radio")

_YAESU_MODES = {"1": "LSB", "2": "USB", "3": "CW", "4": "FM", "5": "AM", "6": "RTTY-L", "7": "CW-R",
                "8": "DATA-L", "9": "RTTY-U", "A": "DATA-FM", "B": "FM-N", "C": "DATA-U", "D": "AM-N"}
_YAESU_AGC = {"0": "off", "1": "fast", "2": "mid", "3": "slow", "4": "auto", "5": "auto (fast)",
              "6": "auto (mid)"}
_YAESU_IDS = {"0310": "FT-950", "0251": "FT-2000", "0252": "FT-2000D", "0241": "FT-450", "0244": "FT-450D",
              "0101": "FTDX9000D", "0102": "FTDX9000 Contest", "0103": "FTDX9000MP",
              "0362": "FTDX5000", "0460": "FT-3000", "0570": "FT-991", "0670": "FT-991A",
              "0462": "FTDX3000", "0681": "FTDX101D", "0682": "FTDX101MP", "0761": "FTDX10",
              "0800": "FT-710"}

# ID → (Hz at KP 00, Hz per step); every other Yaesu: 300 + 10 × KP
_PITCH = {"0310": (300, 50), "0251": (300, 50), "0252": (300, 50),
          "0101": (300, 50), "0102": (300, 50), "0103": (300, 50), "0241": (400, 100), "0244": (400, 100)}


def cw_pitch(kp: str | None, model: str = "") -> int | None:
    """KP answer → Hz. The steps differ per radio (Hamlib, rigs/yaesu: LVL_CWPITCH)."""
    if not kp or not kp.isdigit():
        return None
    base, step = _PITCH.get(model or "", (300, 10))
    return base + step * int(kp)


def _on(v: str | None) -> str | None:
    if v is None or v == "":
        return None
    return "on" if v[-1] not in "0" else "off"


def _pct255(v: str | None) -> str | None:
    if v is None or not v.isdigit():
        return None
    n = int(v)
    return f"{n}  ({round(n / 255 * 100)}%)"


def _num(v: str | None, unit: str = "") -> str | None:
    if v is None:
        return None
    s = v.lstrip("0") or "0"
    if not s.lstrip("+-").isdigit():
        return None
    return f"{int(s)}{(' ' + unit) if unit else ''}"


def _hz(v: str | None) -> str | None:
    if v is None or not v.isdigit() or int(v) == 0:
        return None
    return f"{int(v) / 1e6:.6f} MHz"


def read_yaesu(query) -> list[tuple[str, list[tuple[str, str]]]]:
    q = query
    out: dict[str, list] = {c: [] for c in CATEGORIES}

    def add(cat, lab, val):
        if val is not None:
            out[cat].append((lab, val))

    # receiver
    add("rx", "VFO A", _hz(q("FA;")))
    add("rx", "VFO B", _hz(q("FB;")))
    md = q("MD0;")
    add("rx", "mode", _YAESU_MODES.get((md or "")[-1:]) if md else None)
    fr, ft = q("FR;"), q("FT;")
    if fr is not None and ft is not None:
        add("rx", "rx_tx_vfo", f"RX {'B' if fr[-1:] == '1' else 'A'} · TX {'B' if ft[-1:] == '1' else 'A'}")
        add("rx", "split", "on" if (fr[-1:] or "0") != (ft[-1:] or "0") else "off")
    add("rx", "narrow", _on(q("NA0;")))
    add("rx", "width", _num(q("SH0;")))
    sh = q("IS0;")
    if sh and sh[:1] in "+-" and sh[1:].isdigit():
        add("rx", "if_shift", f"{int(sh):+d} Hz")
    co = q("CO00;")
    add("rx", "contour", _on(co[-1:] if co else None))
    # gain and AGC
    add("gain", "af_gain", _pct255(q("AG0;")))
    add("gain", "rf_gain", _pct255(q("RG0;")))
    add("gain", "squelch", _num(q("SQ0;")))
    gt = q("GT0;")
    add("gain", "agc", _YAESU_AGC.get((gt or "")[-1:]) if gt else None)
    pa = q("PA0;")
    add("gain", "preamp", {"0": "IPO", "1": "AMP 1", "2": "AMP 2"}.get((pa or "")[-1:]) if pa else None)
    ra = q("RA0;")
    add("gain", "att", {"0": "off", "1": "6 dB", "2": "12 dB", "3": "18 dB"}.get((ra or "")[-1:]) if ra else None)
    # noise and filters
    add("noise", "nb", _on(q("NB0;")))
    add("noise", "nb_level", _num(q("NL0;")))
    add("noise", "dnr", _on(q("NR0;")))
    add("noise", "dnr_level", _num(q("RL0;")))
    add("noise", "dnf", _on(q("BC0;")))
    bp = q("BP00;")
    add("noise", "notch", _on(bp[-1:] if bp else None))
    bpl = q("BP01;")
    add("noise", "notch_freq", _num(bpl[-3:] if bpl else None, "× 10 Hz"))
    # transmit
    add("tx", "power", _num(q("PC;"), "W"))
    add("tx", "mic_gain", _num(q("MG;")))
    add("tx", "processor", _on(q("PR0;")))
    add("tx", "proc_level", _num(q("PL;")))
    add("tx", "vox", _on(q("VX;")))
    add("tx", "vox_gain", _num(q("VG;")))
    add("tx", "vox_delay", _num(q("VD;"), "ms"))
    ml = q("ML0;")
    add("tx", "monitor", _on(ml[-1:] if ml else None))
    add("tx", "monitor_level", _num((q("ML1;") or "")[-3:] or None))
    ac = q("AC;")
    add("tx", "tuner", {"0": "off", "1": "on", "2": "tuning"}.get((ac or "")[-1:]) if ac else None)
    tx = q("TX;")
    add("tx", "ptt", {"0": "RX", "1": "TX (CAT)", "2": "TX"}.get((tx or "")[-1:]) if tx else None)
    # CW
    add("cw", "keyer", _on(q("KR;")))
    add("cw", "key_speed", _num(q("KS;"), "WPM"))
    hz = cw_pitch(q("KP;"), (q("ID;") or "")[-4:])
    add("cw", "pitch", f"{hz} Hz" if hz else None)
    add("cw", "break_in", _on(q("BI;")))
    # FM and tones
    ct = q("CT0;")
    add("fm", "tone_mode", {"0": "off", "1": "CTCSS ENC/DEC", "2": "CTCSS ENC", "3": "DCS ENC/DEC",
                            "4": "DCS ENC"}.get((ct or "")[-1:]) if ct else None)
    cn = q("CN00;")
    add("fm", "tone_nr", _num(cn[-3:] if cn else None))
    os_ = q("OS0;")
    add("fm", "shift", {"0": "simplex", "1": "+", "2": "−"}.get((os_ or "")[-1:]) if os_ else None)
    # meters (0–255 on the radio's own scale; PO, ALC, COMP, SWR, ID only while transmitting)
    for cmd, lab in (("SM0;", "S"), ("RM5;", "PO"), ("RM4;", "ALC"), ("RM3;", "COMP"),
                     ("RM6;", "SWR"), ("RM7;", "ID"), ("RM8;", "VDD")):
        v = q(cmd)
        add("meters", lab, _num(v[-3:] if v else None, "/ 255"))
    # radio
    rid = q("ID;")
    add("radio", "model", (_YAESU_IDS.get(rid, f"ID {rid}") if rid else None))
    an = q("AN0;")
    add("radio", "antenna", f"ANT {an[0]}" if an and an[:1].isdigit() else None)   # 'AN0' + port first
    add("radio", "lock", _on(q("LK;")))
    return [(c, out[c]) for c in CATEGORIES if out[c]]


# ── Hamlib (rigctld) ─────────────────────────────────────────────────────────
_H_LEVELS = (("gain", "af_gain", "AF", "pct"), ("gain", "rf_gain", "RF", "pct"),
             ("gain", "squelch", "SQL", "pct"), ("gain", "agc", "AGC", "agc"),
             ("gain", "preamp", "PREAMP", "dB"), ("gain", "att", "ATT", "dB"),
             ("rx", "if_shift", "IF", "Hz"), ("rx", "pbt_in", "PBT_IN", "Hz"),
             ("rx", "pbt_out", "PBT_OUT", "Hz"),
             ("noise", "nr_level", "NR", "pct"), ("noise", "notch_freq", "NOTCHF", "Hz"),
             ("tx", "power", "RFPOWER", "pct"), ("tx", "mic_gain", "MICGAIN", "pct"),
             ("tx", "proc_level", "COMP", "pct"), ("tx", "vox_gain", "VOXGAIN", "pct"),
             ("tx", "vox_delay", "VOXDELAY", "x100ms"), ("tx", "monitor_level", "MONITOR_GAIN", "pct"),
             ("cw", "key_speed", "KEYSPD", "WPM"), ("cw", "pitch", "CWPITCH", "Hz"),
             ("meters", "S", "STRENGTH", "dB"), ("meters", "PO", "RFPOWER_METER_WATTS", "W"),
             ("meters", "SWR", "SWR", ""), ("meters", "ALC", "ALC", ""), ("meters", "COMP", "COMP_METER", "dB"),
             ("meters", "ID", "ID_METER", "A"), ("meters", "VDD", "VD_METER", "V"))
_H_FUNCS = (("noise", "nb", "NB"), ("noise", "dnr", "NR"), ("noise", "dnf", "ANF"),
            ("noise", "notch", "MN"), ("tx", "processor", "COMP"), ("tx", "vox", "VOX"),
            ("tx", "monitor", "MON"), ("tx", "tuner", "TUNER"), ("cw", "break_in", "FBKIN"),
            ("fm", "tone_mode", "TSQL"), ("radio", "lock", "LOCK"), ("gain", "agc_off", "AGC"))
_H_AGC = {0: "off", 1: "superfast", 2: "fast", 3: "slow", 4: "user", 5: "mid", 6: "auto"}


def _fmt_level(v: float, kind: str) -> str:
    if kind == "pct":
        return f"{round(v * 100)}%"
    if kind == "agc":
        return _H_AGC.get(int(v), str(int(v)))
    if kind == "x100ms":
        return f"{int(v) * 100} ms"
    if kind in ("dB", "Hz", "WPM", "W", "V", "A"):
        return f"{v:g} {kind}"
    return f"{v:g}"


def read_hamlib(cmd) -> list[tuple[str, list[tuple[str, str]]]]:
    out: dict[str, list] = {c: [] for c in CATEGORIES}

    def num(line):
        try:
            r = cmd(line)
        except OSError:
            return None
        try:
            return float(r) if r and not r.startswith("RPRT") else None
        except ValueError:
            return None

    f = num("f")
    if f:
        out["rx"].append(("VFO", f"{f / 1e6:.6f} MHz"))
    s = num("s")
    if s is not None:
        out["rx"].append(("split", "on" if s else "off"))
    for cat, lab, name, kind in _H_LEVELS:
        v = num(f"l {name}")
        if v is not None:
            out[cat].append((lab, _fmt_level(v, kind)))
    for cat, lab, name in _H_FUNCS:
        v = num(f"u {name}")
        if v is not None:
            out[cat].append((lab, "on" if v else "off"))
    p = num("t")
    if p is not None:
        out["tx"].append(("ptt", "TX" if p else "RX"))
    return [(c, out[c]) for c in CATEGORIES if out[c]]


# ── receive filter as it sits in the audio (decoder waterfall, 0–3000 Hz) ─────────────────────────────
# SH width index → Hz per mode group (index 00 = the default, which depends on NARROW). From Hamlib
# (rigs/yaesu/ft950.c): SSB for LSB/USB; the CW table for CW, RTTY and DATA (PKT).
_WIDTHS = {
    "0310": {"ssb": ((0, 200, 400, 600, 850, 1100, 1350, 1500, 1650, 1800, 1950, 2100, 2250, 2400,
                      2450, 2500, 2600, 2700, 2800, 2900, 3000), (2400, 1800)),
             "cw": ((0, 0, 0, 100, 200, 300, 400, 500, 800, 1200, 1400, 1700, 2000, 2400), (500, 300))},
}
_GROUP = {"LSB": "ssb", "USB": "ssb", "CW": "cw", "CW-R": "cw", "RTTY-L": "cw", "RTTY-U": "cw",
          "DATA-L": "cw", "DATA-U": "cw"}
SSB_CENTRE = 1500           # SSB / DATA: the filter sits around 1500 Hz audio (2400 Hz wide = 300–2700)
RTTY_CENTRE = 2125          # RTTY: mark tone


def read_yaesu_filter(query, model: str = "") -> dict | None:
    """{mode, width, lo, hi, shift, notch, contour, pitch}: the radio's receive filter as it lands in the
    audio. lo/hi None = the radio does not say (or AM/FM: the whole audio); notch / contour None = off.
    Only what the radio answers; None when it answers nothing at all."""
    q = query
    md = q("MD0;")
    mode = _YAESU_MODES.get((md or "")[-1:]) if md else None
    if mode is None:
        return None
    out = {"mode": mode, "width": None, "lo": None, "hi": None, "shift": 0, "notch": None, "contour": None,
           "pitch": None}
    tab = _WIDTHS.get(model or "")
    grp = _GROUP.get(mode)
    sh = q("IS0;")
    if sh and sh[:1] in "+-" and sh[1:].isdigit():
        out["shift"] = int(sh)
    if tab and grp:
        widths, defaults = tab[grp]
        w = q("SH0;")
        idx = int(w[-2:]) if w and w[-2:].isdigit() else None
        if idx is not None:
            if 0 < idx < len(widths) and widths[idx]:
                out["width"] = widths[idx]
            elif idx == 0:
                na = q("NA0;")
                out["width"] = defaults[1 if na and na[-1:] == "1" else 0]
        if mode.startswith("CW"):
            out["pitch"] = cw_pitch(q("KP;"), model)
        centre = (out["pitch"] or 700) if mode.startswith("CW") else RTTY_CENTRE if mode.startswith("RTTY") \
            else SSB_CENTRE
        if out["width"]:
            c = centre + out["shift"]
            out["lo"], out["hi"] = max(0, c - out["width"] / 2), min(3000, c + out["width"] / 2)
    bp = q("BP00;")
    if bp and bp[-1:] not in ("", "0"):
        f = q("BP01;")
        if f and f.isdigit() and 0 < int(f) <= 300:
            out["notch"] = int(f) * 10                                 # × 10 Hz
    co = q("CO00;")
    if co and co[-1:] not in ("", "0"):
        f = q("CO01;")
        if f and f.isdigit() and 10 <= int(f) <= 3200:
            out["contour"] = int(f)
    return out
