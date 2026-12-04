"""
HAMIOS 6.0.14 — één plek voor de tijd op het scherm.

Alle tijden die HAMIOS toont gaan hierdoorheen:
  - standaard in **QTH-tijd**: de tijdzone van de QTH (niet die van de pc), met
    zomertijd als het vinkje *Zomertijd (DST)* aan staat (standaard aan); uit =
    het hele jaar de standaardtijd (wintertijd) van die zone;
  - met het vinkje *Tijden in UTC* alles in UTC.

Bronnen die in UTC leveren (DX-spots "14:35", EiBi-schema "0600-0800") worden
hier omgerekend. Interne berekeningen blijven in UTC; dit is alleen voor weergave.

De tijdzone van de QTH komt uit de cache van modules/header (timezonefinder); is
die er nog niet, dan tijdelijk de tijdzone van de pc (de bovenbalk zoekt hem op).
"""

from __future__ import annotations

import datetime as _dt
import threading
import time

UTC = _dt.timezone.utc

_lock = threading.Lock()
_state = {"lat": None, "lon": None, "utc": False, "dst": True}
_zone_cache: dict = {}            # (lat, lon) → ZoneInfo
_miss_at: dict = {}               # (lat, lon) → monotonic tijd van de laatste mislukte poging
_MISS_RETRY_S = 20.0


def configure(lat: float | None = None, lon: float | None = None,
              utc: bool | None = None, dst: bool | None = None):
    """Vanuit de instellingen (Core.apply_config) en bij een nieuwe QTH."""
    with _lock:
        if lat is not None:
            _state["lat"] = float(lat)
        if lon is not None:
            _state["lon"] = float(lon)
        if utc is not None:
            _state["utc"] = bool(utc)
        if dst is not None:
            _state["dst"] = bool(dst)


def configure_from(cfg):
    configure(getattr(cfg, "qth_lat", None), getattr(cfg, "qth_lon", None),
              bool(getattr(cfg, "time_utc", False)), bool(getattr(cfg, "time_dst", True)))


def is_utc() -> bool:
    return _state["utc"]


def _pc_zone():
    return _dt.datetime.now().astimezone().tzinfo


def qth_zone():
    """Tijdzone van de QTH (ZoneInfo), of die van de pc als hij nog onbekend is."""
    lat, lon = _state["lat"], _state["lon"]
    if lat is None or lon is None:
        return _pc_zone()
    key = (round(lat, 2), round(lon, 2))
    z = _zone_cache.get(key)
    if z is not None:
        return z
    if time.monotonic() - _miss_at.get(key, -1e9) < _MISS_RETRY_S:
        return _pc_zone()
    try:
        import zoneinfo
        from .header import tz_name_cached
        name = tz_name_cached(lat, lon)
        if name:
            z = zoneinfo.ZoneInfo(name)
            _zone_cache[key] = z
            return z
    except Exception:
        pass
    _miss_at[key] = time.monotonic()
    return _pc_zone()


def remember(lat: float, lon: float, zone):
    """De bovenbalk heeft de tijdzone van (lat, lon) gevonden: meteen gebruiken."""
    key = (round(float(lat), 2), round(float(lon), 2))
    _zone_cache[key] = zone
    _miss_at.pop(key, None)


def _aware(t: _dt.datetime) -> _dt.datetime:
    """Naïeve tijden zijn pc-tijd (datetime.now()); maak er een tijd met zone van."""
    return t if t.tzinfo is not None else t.astimezone()


def _std_name(zone, year: int) -> str | None:
    """Afkorting van de standaardtijd (b.v. CET), uit een datum zonder zomertijd."""
    for month in (1, 7):
        d = _dt.datetime(year, month, 15, 12, tzinfo=zone)
        if not d.dst():
            return d.tzname()
    return None


def local(t: _dt.datetime) -> _dt.datetime:
    """t in de weergavetijd: UTC, of QTH-tijd (met of zonder zomertijd)."""
    t = _aware(t)
    if _state["utc"]:
        return t.astimezone(UTC)
    return qth_time(t)


def qth_time(t: _dt.datetime) -> _dt.datetime:
    """t in QTH-tijd (met of zonder zomertijd), ook als de weergave op UTC staat
    (de klok in de bovenbalk toont beide)."""
    t = _aware(t)
    zone = qth_zone()
    loc = t.astimezone(zone)
    if _state["dst"]:
        return loc
    shift = loc.dst() or _dt.timedelta(0)
    if not shift:
        return loc
    off = loc.utcoffset() - shift
    name = _std_name(zone, loc.year) or _offset_name(off)
    return t.astimezone(_dt.timezone(off, name))


def _offset_name(off: _dt.timedelta) -> str:
    mins = int(off.total_seconds() // 60)
    sign = "+" if mins >= 0 else "-"
    h, m = divmod(abs(mins), 60)
    return f"UTC{sign}{h}" + (f":{m:02d}" if m else "")


def now() -> _dt.datetime:
    return local(_dt.datetime.now(UTC))


def fmt(t: _dt.datetime | None, f: str = "%H:%M", empty: str = "—") -> str:
    if t is None:
        return empty
    return local(t).strftime(f)


def hm(t: _dt.datetime | None, empty: str = "—") -> str:
    return fmt(t, "%H:%M", empty)


def zone_label(t: _dt.datetime | None = None, qth: bool = False) -> str:
    """Naam van de weergavetijd: 'UTC', 'CET', 'CEST' of 'UTC+5:30'.
    qth=True: altijd de naam van de QTH-tijd (ook als de weergave op UTC staat)."""
    if _state["utc"] and not qth:
        return "UTC"
    loc = qth_time(t or _dt.datetime.now(UTC))
    name = loc.tzname() or ""
    # zones zonder afkorting geven '+03'; Windows geeft voor de pc-zone een lange naam
    if not name or name[0] in "+-" or " " in name or len(name) > 6:
        return _offset_name(loc.utcoffset() or _dt.timedelta(0))
    return name


def from_utc_hhmm(hhmm: str, ref: _dt.datetime | None = None) -> str:
    """'14:35' of '1435' (UTC) → dezelfde tijd in de weergavetijd ('15:35').
    Onleesbaar: ongewijzigd terug."""
    s = (hhmm or "").strip().rstrip("Zz")
    try:
        if ":" in s:
            h, m = (int(x) for x in s.split(":")[:2])
        elif len(s) == 4 and s.isdigit():
            h, m = int(s[:2]), int(s[2:])
        else:
            return hhmm
        base = ref or _dt.datetime.now(UTC)
        t = base.astimezone(UTC).replace(hour=h, minute=m, second=0, microsecond=0)
        return local(t).strftime("%H:%M")
    except (ValueError, TypeError):
        return hhmm


def from_utc_range(rng: str, ref: _dt.datetime | None = None) -> str:
    """'0600-0800' (UTC, zoals EiBi) → '07:00–09:00' in de weergavetijd."""
    s = (rng or "").strip()
    parts = s.replace("–", "-").split("-")
    if len(parts) != 2:
        return rng
    a, b = from_utc_hhmm(parts[0], ref), from_utc_hhmm(parts[1], ref)
    if a == parts[0] and b == parts[1]:
        return rng
    return f"{a}–{b}"
