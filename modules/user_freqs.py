"""
HAMIOS 6 — own frequency list ("Eigen frequenties").

Kept in its own file, config/hamios_user_freqs.json, so an EiBi update or a
new SpyStations list never touches it. The Listen page shows these entries in
every list (Broadcast, Numbers stations, Digital modes).

Entry: {"id", "khz", "name", "mode", "utc" ("HHMM-HHMM" or ""), "days", "note"}
"""

from __future__ import annotations

import json
import os
import re
import uuid

from ._appdir import APP_DIR

MODES = ["AM", "USB", "LSB", "CW", "FM", "FT8", "FT4", "WSPR", "JS8Call", "RTTY", "DRM"]


def path() -> str:
    return os.path.join(APP_DIR, "config", "hamios_user_freqs.json")


def _clean(e: dict) -> dict | None:
    try:
        khz = float(e.get("khz"))
    except (TypeError, ValueError):
        return None
    if not 1 <= khz <= 3_000_000:
        return None
    utc = str(e.get("utc", "") or "").strip()
    if utc and not valid_utc(utc):
        utc = ""
    return {"id": str(e.get("id") or uuid.uuid4().hex[:12]), "khz": khz,
            "name": str(e.get("name", "") or "").strip(), "mode": str(e.get("mode", "") or "").strip(),
            "utc": utc, "days": str(e.get("days", "") or "").strip(), "note": str(e.get("note", "") or "").strip()}


def valid_utc(s: str) -> bool:
    m = re.fullmatch(r"(\d{2}):?(\d{2})\s*-\s*(\d{2}):?(\d{2})", s.strip())
    return bool(m) and int(m[1]) < 24 and int(m[3]) <= 24 and int(m[2]) < 60 and int(m[4]) < 60


def norm_utc(s: str) -> str:
    """'7:00-9:30', '0700 - 0930' -> '0700-0930' ('' when empty or invalid)."""
    s = s.strip().replace(" ", "")
    m = re.fullmatch(r"(\d{1,2}):?(\d{2})-(\d{1,2}):?(\d{2})", s)
    if not m:
        return ""
    out = f"{int(m[1]):02d}{m[2]}-{int(m[3]):02d}{m[4]}"
    return out if valid_utc(out) else ""


def load() -> list[dict]:
    try:
        with open(path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    out = [c for c in (_clean(e) for e in data if isinstance(e, dict)) if c] if isinstance(data, list) else []
    out.sort(key=lambda e: e["khz"])
    return out


def save(entries: list[dict]) -> None:
    p = path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump([c for c in (_clean(e) for e in entries) if c], f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def put(entry: dict) -> dict:
    """Add, or replace the entry with the same id. Returns the stored entry."""
    e = _clean(entry)
    if e is None:
        raise ValueError("invalid frequency")
    rest = [x for x in load() if x["id"] != e["id"]]
    save(rest + [e])
    return e


def remove(entry_id: str) -> bool:
    entries = load()
    keep = [e for e in entries if e["id"] != entry_id]
    if len(keep) == len(entries):
        return False
    save(keep)
    return True


def get(entry_id: str) -> dict | None:
    return next((e for e in load() if e["id"] == entry_id), None)
