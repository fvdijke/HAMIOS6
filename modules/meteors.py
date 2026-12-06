"""
HAMIOS 6.2 — meteoren: meteor scatter (MS), live MSK144 en vuurbollen.

Rekenwerk zonder Qt, zodat het los te testen is:

  - SHOWERS          de grote zwermen (IMO-kalender) met radiant, activiteit en snelheid
  - zhr_on(...)      verwachte ZHR van een zwerm op een moment (piek met afname ernaast)
  - radiant_alt(...) hoogte van de radiant boven de QTH (graden)
  - sporadic(...)    dagelijkse gang van sporadische meteoren (max ~06, min ~18 lokale zonnetijd)
  - forecast(...)    24 uur vooruit: per uur een MS-index, het beste venster en het niveau
  - parse_msk(...)   MSK144-meldingen van PSK Reporter (de live meteor scatter)
  - parse_fireballs(...) vuurbollen van NASA CNEOS (bolides; daar kunnen meteorieten bij vallen)

De MS-index is een indicatie, geen voorspelling: sporadische meteoren als
'equivalente ZHR' van 10 op hun hoogtepunt, plus per actieve zwerm ZHR × sin(hoogte
radiant). Een radiant onder de horizon levert niets.
"""

from __future__ import annotations

import datetime as dt
import math

UTC = dt.timezone.utc

# (id, piek maand, piek dag, ZHR, halve breedte rond de piek in dagen,
#  actief van (m, d) tot (m, d), radiant RA°, Dec°, snelheid km/s, dagzwerm)
# Bron: IMO Meteor Shower Calendar; de radiant verschuift een paar graden per week,
# voor de hoogte boven de horizon is de piekwaarde ruim nauwkeurig genoeg.
SHOWERS = [
    ("QUA", 1, 3, 110, 0.6, (12, 28), (1, 12), 230.0, 49.0, 41, False),
    ("LYR", 4, 22, 18, 1.0, (4, 14), (4, 30), 271.0, 34.0, 49, False),
    ("ETA", 5, 6, 50, 4.0, (4, 19), (5, 28), 338.0, -1.0, 66, False),
    ("ARI", 6, 7, 30, 4.0, (5, 14), (6, 24), 44.0, 24.0, 38, True),
    ("ZPE", 6, 9, 20, 4.0, (5, 20), (7, 5), 62.0, 23.0, 29, True),
    ("SDA", 7, 30, 25, 5.0, (7, 12), (8, 23), 340.0, -16.0, 41, False),
    ("PER", 8, 12, 100, 2.0, (7, 17), (8, 24), 48.0, 58.0, 59, False),
    ("DRA", 10, 8, 10, 0.5, (10, 6), (10, 10), 262.0, 54.0, 20, False),
    ("ORI", 10, 21, 20, 4.0, (10, 2), (11, 7), 95.0, 16.0, 66, False),
    ("LEO", 11, 17, 15, 1.0, (11, 6), (11, 30), 152.0, 22.0, 71, False),
    ("GEM", 12, 14, 150, 2.0, (12, 4), (12, 20), 112.0, 33.0, 35, False),
    ("URS", 12, 22, 10, 0.6, (12, 17), (12, 26), 217.0, 76.0, 33, False),
]
BY_ID = {s[0]: s for s in SHOWERS}

SPORADIC_ZHR = 10.0          # sporadische meteoren op hun hoogtepunt, als 'equivalente ZHR'
LEVELS = ((50.0, "excellent"), (20.0, "good"), (8.0, "moderate"), (0.0, "low"))
MS_RANGE_KM = 2300           # verder reikt meteor scatter niet (één sprong via ~100 km hoogte)


# ── tijd en hemel ─────────────────────────────────────────────────────────────
def _utc(t: dt.datetime) -> dt.datetime:
    return t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)


def gmst_deg(t: dt.datetime) -> float:
    """Greenwich Mean Sidereal Time in graden."""
    t = _utc(t)
    jd = t.timestamp() / 86400.0 + 2440587.5
    d = jd - 2451545.0
    return (280.46061837 + 360.98564736629 * d) % 360.0


def radiant_alt(ra: float, dec: float, lat: float, lon: float, t: dt.datetime) -> float:
    """Hoogte (graden) van een punt aan de hemel (RA/Dec in graden) boven de horizon."""
    h = math.radians((gmst_deg(t) + lon - ra) % 360.0)
    la, de = math.radians(lat), math.radians(dec)
    s = math.sin(la) * math.sin(de) + math.cos(la) * math.cos(de) * math.cos(h)
    return math.degrees(math.asin(max(-1.0, min(1.0, s))))


def local_solar_hour(lon: float, t: dt.datetime) -> float:
    t = _utc(t)
    return (t.hour + t.minute / 60.0 + lon / 15.0) % 24.0


def sporadic(lon: float, t: dt.datetime) -> float:
    """0,2 … 1: sporadische meteoren, het meest rond 06 en het minst rond 18 uur
    lokale zonnetijd (de aarde 'loopt' 's ochtends tegen de meteoren in)."""
    hr = local_solar_hour(lon, t)
    return 0.6 + 0.4 * math.cos(2 * math.pi * (hr - 6.0) / 24.0)


# ── zwermen ───────────────────────────────────────────────────────────────────
def _peak_near(s, t: dt.datetime) -> dt.datetime:
    """Piekmoment (12 UTC) van zwerm s dat het dichtst bij t ligt."""
    best = None
    for yr in (t.year - 1, t.year, t.year + 1):
        p = dt.datetime(yr, s[1], s[2], 12, tzinfo=UTC)
        if best is None or abs((p - t).total_seconds()) < abs((best - t).total_seconds()):
            best = p
    return best


def _active(s, t: dt.datetime) -> bool:
    (m0, d0), (m1, d1) = s[5], s[6]
    md = (t.month, t.day)
    if (m0, d0) <= (m1, d1):
        return (m0, d0) <= md <= (m1, d1)
    return md >= (m0, d0) or md <= (m1, d1)            # over de jaarwisseling (Quadrantiden)


def zhr_on(sid: str, t: dt.datetime) -> float:
    """Verwachte ZHR: de piekwaarde, halverend per 'halve breedte' dagen ernaast;
    0 buiten de activiteitsperiode."""
    s = BY_ID[sid]
    t = _utc(t)
    if not _active(s, t):
        return 0.0
    days = abs((t - _peak_near(s, t)).total_seconds()) / 86400.0
    return s[3] * 2.0 ** (-days / s[4])


def active(t: dt.datetime, min_zhr: float = 2.0) -> list[dict]:
    """Actieve zwermen op moment t, sterkste eerst."""
    t = _utc(t)
    out = []
    for s in SHOWERS:
        z = zhr_on(s[0], t)
        if z >= min_zhr:
            out.append({"id": s[0], "zhr": z, "zhr_max": s[3], "peak": _peak_near(s, t),
                        "ra": s[7], "dec": s[8], "vel": s[9], "day": s[10]})
    return sorted(out, key=lambda x: -x["zhr"])


def upcoming(t: dt.datetime, n: int = 3) -> list[dict]:
    """De volgende n piekmomenten (vanaf vandaag; een piek van vandaag telt mee)."""
    t = _utc(t)
    start = t - dt.timedelta(hours=12)
    peaks = []
    for s in SHOWERS:
        for yr in (t.year, t.year + 1):
            p = dt.datetime(yr, s[1], s[2], 12, tzinfo=UTC)
            if p >= start:
                peaks.append({"id": s[0], "peak": p, "zhr_max": s[3], "day": s[10]})
                break
    return sorted(peaks, key=lambda x: x["peak"])[:n]


# ── MS-index ──────────────────────────────────────────────────────────────────
def index_at(lat: float, lon: float, t: dt.datetime) -> tuple[float, list[tuple[str, float, float]]]:
    """(index, [(zwerm, bijdrage, hoogte radiant)]) op moment t."""
    total = SPORADIC_ZHR * sporadic(lon, t)
    parts = []
    for sh in active(t):
        alt = radiant_alt(sh["ra"], sh["dec"], lat, lon, t)
        c = sh["zhr"] * math.sin(math.radians(alt)) if alt > 0 else 0.0
        parts.append((sh["id"], c, alt))
        total += c
    return total, parts


def level(index: float) -> str:
    for lim, name in LEVELS:
        if index >= lim:
            return name
    return "low"


def forecast(lat: float, lon: float, t: dt.datetime, hours: int = 24) -> dict:
    """Per uur (vanaf het huidige hele uur) de MS-index, de hoogte van de radiant van
    de sterkste actieve zwerm, en het beste venster van 3 uur."""
    t = _utc(t)
    t0 = t.replace(minute=0, second=0, microsecond=0)
    showers = active(t)
    main = showers[0] if showers else None
    rows = []
    for i in range(hours):
        ti = t0 + dt.timedelta(hours=i, minutes=30)
        idx, _parts = index_at(lat, lon, ti)
        alt = radiant_alt(main["ra"], main["dec"], lat, lon, ti) if main else None
        rows.append({"t": t0 + dt.timedelta(hours=i), "index": idx,
                     "sporadic": SPORADIC_ZHR * sporadic(lon, ti), "alt": alt})
    best_i, best_v = 0, -1.0
    for i in range(max(1, hours - 2)):
        v = sum(r["index"] for r in rows[i:i + 3]) / len(rows[i:i + 3])
        if v > best_v:
            best_i, best_v = i, v
    now_idx, parts = index_at(lat, lon, t)
    return {"rows": rows, "now": now_idx, "level": level(now_idx), "parts": parts,
            "main": main, "best_start": rows[best_i]["t"],
            "best_end": rows[min(best_i + 2, hours - 1)]["t"] + dt.timedelta(hours=1),
            "best_index": best_v, "best_level": level(best_v)}


# ── frequenties ───────────────────────────────────────────────────────────────
def ms_frequencies(lon: float) -> list[tuple[str, int, str]]:
    """MSK144-aanroepfrequenties (band, Hz, mode) voor de regio van de QTH:
    IARU-regio 2 (Amerika) gebruikt andere dan regio 1 en 3."""
    if lon < -25:
        return [("6m", 50_260_000, "MSK144"), ("2m", 144_150_000, "MSK144")]
    return [("6m", 50_280_000, "MSK144"), ("4m", 70_230_000, "MSK144"), ("2m", 144_360_000, "MSK144")]


# ── live: MSK144 via PSK Reporter ────────────────────────────────────────────
def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(a)))


def band_of_hz(hz: float) -> str:
    mhz = hz / 1e6
    for name, lo, hi in (("10m", 28, 29.7), ("6m", 50, 54), ("4m", 69.9, 70.5), ("2m", 144, 148),
                         ("1.25m", 220, 225), ("70cm", 420, 450)):
        if lo <= mhz <= hi:
            return name
    return ""


def parse_msk(data: dict, locator_to_latlon) -> list[dict]:
    """MSK144-meldingen (PSK Reporter JSON) → [{tx, rx, tx_ll, rx_ll, hz, band, snr, t}].
    Alleen VHF (vanaf 10 m): MSK144 op HF is geen meteor scatter. Dubbele paden
    (zelfde zender en ontvanger) één keer, de nieuwste."""
    seen: dict[tuple, dict] = {}
    for it in (data or {}).get("receptionReport", []) or []:
        try:
            hz = float(it.get("frequency") or 0)
        except (TypeError, ValueError):
            continue
        band = band_of_hz(hz)
        if not band:
            continue
        tx_ll = locator_to_latlon(str(it.get("senderLocator", "")))
        rx_ll = locator_to_latlon(str(it.get("receiverLocator", "")))
        if not tx_ll or not rx_ll:
            continue
        tx, rx = str(it.get("senderCallsign", "")), str(it.get("receiverCallsign", ""))
        try:
            ts = int(it.get("flowStartSeconds") or 0)
        except (TypeError, ValueError):
            ts = 0
        try:
            snr = int(it.get("sNR", 0))
        except (TypeError, ValueError):
            snr = 0
        rec = {"tx": tx, "rx": rx, "tx_ll": tx_ll, "rx_ll": rx_ll, "hz": hz, "band": band,
               "snr": snr, "t": ts, "km": round(distance_km(*tx_ll, *rx_ll))}
        key = (tx, rx)
        if key not in seen or ts > seen[key]["t"]:
            seen[key] = rec
    return sorted(seen.values(), key=lambda r: -r["t"])


def msk_stats(reports: list[dict], lat: float, lon: float) -> dict:
    """Totaal, per band, en hoeveel paden een eindpunt binnen MS-bereik van de QTH hebben."""
    bands: dict[str, int] = {}
    near = 0
    for r in reports:
        bands[r["band"]] = bands.get(r["band"], 0) + 1
        if min(distance_km(lat, lon, *r["tx_ll"]), distance_km(lat, lon, *r["rx_ll"])) <= MS_RANGE_KM:
            near += 1
    return {"total": len(reports), "near": near,
            "bands": dict(sorted(bands.items(), key=lambda kv: -kv[1]))}


# ── vuurbollen: NASA CNEOS ───────────────────────────────────────────────────
def parse_fireballs(data: dict) -> list[dict]:
    """CNEOS fireball.api → [{t, lat, lon, energy_j, kt, alt_km, vel}] (nieuwste eerst).
    'energy' is uitgestraalde energie in 10^10 J, 'impact-e' de geschatte totale
    inslagenergie in kiloton TNT."""
    fields = (data or {}).get("fields") or []
    idx = {f: i for i, f in enumerate(fields)}
    need = ("date", "lat", "lat-dir", "lon", "lon-dir")
    if any(f not in idx for f in need):
        return []
    out = []

    def num(row, f):
        try:
            v = row[idx[f]] if f in idx else None
            return float(v) if v not in (None, "") else None
        except (TypeError, ValueError):
            return None
    for row in data.get("data") or []:
        lat, lon = num(row, "lat"), num(row, "lon")
        if lat is None or lon is None:
            continue
        if str(row[idx["lat-dir"]]).upper() == "S":
            lat = -lat
        if str(row[idx["lon-dir"]]).upper() == "W":
            lon = -lon
        try:
            t = dt.datetime.strptime(str(row[idx["date"]]), "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
        except ValueError:
            continue
        e = num(row, "energy")
        out.append({"t": t, "lat": lat, "lon": lon,
                    "energy_j": e * 1e10 if e is not None else None,
                    "kt": num(row, "impact-e"), "alt_km": num(row, "alt"), "vel": num(row, "vel")})
    return sorted(out, key=lambda f: f["t"], reverse=True)
