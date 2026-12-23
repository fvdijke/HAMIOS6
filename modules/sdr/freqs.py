"""
HAMIOS 6 — the SDR window's own frequency list (APP_DIR/config/sdr_freqs.json).

Each entry: {"name", "hz", "mode", "bw", "group", "note"}. Kept apart from the Listen page's
own frequencies: these also remember mode and bandwidth for the SDR.
"""

from __future__ import annotations

import json
import os

from modules._appdir import APP_DIR

PATH = os.path.join(APP_DIR, "config", "sdr_freqs.json")
GROUPS = ("HF", "VHF/UHF", "Broadcast", "Utility", "Other")

EXAMPLES = [
    {"name": "40 m SSB", "hz": 7_130_000, "mode": "LSB", "bw": 2700, "group": "HF", "note": ""},
    {"name": "FT8 20 m", "hz": 14_074_000, "mode": "USB", "bw": 3000, "group": "HF", "note": ""},
    {"name": "DWD WEFAX", "hz": 7_878_100, "mode": "USB", "bw": 3000, "group": "Utility", "note": "DDK3"},
    {"name": "Aviation emergency", "hz": 121_500_000, "mode": "AM", "bw": 8000, "group": "Utility", "note": ""},
    {"name": "ISS", "hz": 145_800_000, "mode": "FM", "bw": 12500, "group": "VHF/UHF", "note": "voice"},
    {"name": "FM broadcast", "hz": 100_700_000, "mode": "WFM", "bw": 180000, "group": "Broadcast", "note": ""},
]


def load(path: str = PATH) -> list[dict]:
    if not os.path.exists(path):
        return [dict(e) for e in EXAMPLES]
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return [dict(e) for e in EXAMPLES]
    out = []
    for e in data if isinstance(data, list) else []:
        try:
            out.append({"name": str(e.get("name", "")), "hz": int(e["hz"]), "mode": str(e.get("mode", "USB")),
                        "bw": int(e.get("bw", 0) or 0), "group": str(e.get("group", "Other")),
                        "note": str(e.get("note", ""))})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def save(entries: list[dict], path: str = PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sorted(entries, key=lambda e: e["hz"]), f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def fmt_khz(hz: int) -> str:
    """7130000 → '7.130,000' (kHz with grouping, as on the display)."""
    k = hz / 1000
    whole = int(k)
    frac = round((k - whole) * 1000)
    if frac == 1000:
        whole, frac = whole + 1, 0
    return f"{whole:,}".replace(",", ".") + f",{frac:03d}"
