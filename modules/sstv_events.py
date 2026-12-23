"""
HAMIOS — SSTV vanuit de ruimte: wanneer zendt het ISS (of een andere satelliet) beelden uit?

ARISS kondigt elke uitzending aan op één webpagina, in gewone tekst maar met een vast patroon:
een datumkop, "Begins <datum> <tijd> UTC", "Concludes <datum> <tijd> UTC", de frequentie en de
mode. parse_ariss() leest dat. Een bericht telt alleen als begin én einde (datum en tijd) en de
frequentie erin staan; bij twijfel liever niets tonen dan een verkeerd tijdstip.

Daarnaast een eigen lijstje op hamios.space, voor wat ARISS niet meldt en voor correcties. Het
gaat vóór op ARISS voor dezelfde satelliet in dezelfde periode, en mag ontbreken:

    {"events": [{"sat": "ISS", "norad": 25544, "start": "2027-02-03T10:00Z", "end": "2027-02-08T16:00Z",
                 "mhz": 437.55, "mode": "Robot 36", "title": "Series 36", "url": "https://www.ariss.org/…",
                 "off": true          (mag weg) uitzending gaat niet door: niet tonen
    }]}

Cache: config/hamios_sstv.json, ook met de al gegeven meldingen, zodat een herstart ze niet herhaalt.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import time

from ._appdir import APP_DIR
from .safe_json import write

ARISS_URL = "https://www.ariss.org/upcoming-sstv-events.html"
OWN_URL = "https://hamios.space/hamios6/sstv.json"
CACHE_FILE = os.path.join(APP_DIR, "config", "hamios_sstv.json")

ISS, RS38S = 25544, 57189
ISS_MHZ = 437.55                 # used for SSTV since 2026 (145.800 before); see iss_mhz
MIN_INTERVAL_S = 10 * 60          # ook 'Nu verversen' niet vaker
RETRY_S = 60 * 60                 # na een mislukte poging
MAX_DAYS = 21                     # langer duurt een uitzending niet: dan is de tekst verkeerd gelezen
MAX_AHEAD = 60                    # zoveel dagen vooruit kondigt ARISS hooguit aan (anders: verkeerd gelezen)
KEEP_DAYS = 60                    # afgelopen uitzendingen zo lang tonen
DAY_BEFORE_H = 24                 # melding zoveel uur voor het begin
PASS_BEFORE_MIN = 10              # melding zoveel minuten voor een overkomst
MIN_EL = 10.0                     # lagere overkomsten geven zelden een bruikbaar beeld
PASS_DAYS = 7                     # verder vooruit zijn de baangegevens te onnauwkeurig

_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
# kop van een bericht: 2026-11-05 of (soms) 12-04-2025, maand voorop
_HEAD = re.compile(r"(?<![\d./-])(?:(20\d\d)-(\d\d)-(\d\d)|(\d\d)-(\d\d)-(20\d\d))"
                   r"(?=\s+(?:SSTV|Expedition|ISS|ARISS|Series)\b)")
_BEGIN = re.compile(r"\b(?:begins?|starts?|start(?:ing)?)\b", re.I)
_END = re.compile(r"\b(?:concludes?|ends?)\b", re.I)
_DATE = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s*(\d{1,2})(?:st|nd|rd|th)?\b"
                   r"(?:\s*,?\s*(20\d\d))?", re.I)
_TIME = re.compile(r"\b(\d{1,2}):(\d\d)\s*(?:UTC|GMT|Z)\b", re.I)
_MHZ = re.compile(r"(?<!\d)(14[4-6]\.\d{1,3}|43[5-8]\.\d{1,3})[\s_]*MHz", re.I)
_MODE = re.compile(r"\b(Robot\s*(?:36|72)|PD\s*-?\s*(?:50|90|120|160|180|240|290)|Martin\s*M?\s*[12]|"
                   r"Scottie\s*(?:S?\s*[12]|DX))\b", re.I)
_SERIES = re.compile(r"\bSeries\s*-?\s*(\d+)", re.I)
_THEME = re.compile(r"[\"“”]([^\"“”]{3,60})[\"“”]")


def iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def parse_iso(s) -> dt.datetime | None:
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)


def _mode_name(s: str) -> str:
    s = re.sub(r"[\s-]+", "", s).upper()
    for word, nice in (("ROBOT", "Robot "), ("PD", "PD "), ("MARTIN", "Martin M"), ("SCOTTIE", "Scottie ")):
        if s.startswith(word):
            rest = s[len(word):]
            if word == "MARTIN":
                rest = rest.lstrip("M")
            elif word == "SCOTTIE" and rest in ("1", "2"):
                rest = "S" + rest
            return nice + rest
    return s


# ── ARISS-pagina ─────────────────────────────────────────────────────────────
def page_text(body: bytes) -> str:
    s = body.decode("utf-8", "replace")
    s = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"[\s\u200b\u00a0]+", " ", s)


def _moment(text: str, posted: dt.date, day_only: tuple[int, int] | None = None) -> dt.datetime | None:
    """De eerste datum en de eerste tijd in dit stukje tekst (volgorde maakt niet uit).
    day_only: (uur, minuut) als er nog geen tijd bekend is."""
    d, h = _DATE.search(text), _TIME.search(text)
    if not d or (not h and day_only is None):
        return None
    hh, mm = (int(h[1]), int(h[2])) if h else day_only
    month, day = _MONTHS[d[1][:3].lower()], int(d[2])
    year = int(d[3]) if d[3] else posted.year + (1 if month < posted.month - 6 else 0)
    try:
        return dt.datetime(year, month, day, hh, mm, tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def _event(text: str, posted: dt.date) -> dict | None:
    """'tbd': alleen de datums zijn aangekondigd, de tijden nog niet (dan hele dagen in UTC)."""
    f = _MHZ.search(text)
    if not f:
        return None
    for b, tbd in [(b, tbd) for tbd in (False, True) for b in _BEGIN.finditer(text)]:
        e = _END.search(text, b.end(), b.end() + 160)
        if not e:
            continue
        start = _moment(text[b.end(): e.start()], posted, (0, 0) if tbd else None)
        end = _moment(text[e.end(): e.end() + 90], posted, (23, 59) if tbd else None)
        if start and end and dt.timedelta(0) < end - start <= dt.timedelta(days=MAX_DAYS) \
                and -3 <= (start.date() - posted).days <= MAX_AHEAD:
            break
    else:
        return None
    m, n, th = _MODE.search(text), _SERIES.search(text), _THEME.search(text[:b.start()])
    rs = re.search(r"\bRS-?38S\b", text, re.I)
    title = " · ".join(x for x in (f"ARISS Series {n[1]}" if n else "ARISS", th[1].strip() if th else "") if x)
    return {"sat": "RS-38S" if rs else "ISS", "norad": RS38S if rs else ISS, "start": iso(start), "end": iso(end),
            "mhz": float(f[1]), "mode": _mode_name(m[1]) if m else "", "title": title, "url": ARISS_URL,
            **({"tbd": True} if tbd else {})}


def parse_ariss(body: bytes) -> list[dict]:
    """De uitzendingen op de ARISS-pagina, nieuwste bericht eerst."""
    text = page_text(body)
    heads = list(_HEAD.finditer(text))
    out: list[dict] = []
    for h, nxt in zip(heads, heads[1:] + [None]):
        try:
            posted = dt.date(int(h[1] or h[6]), int(h[2] or h[4]), int(h[3] or h[5]))
        except ValueError:
            continue
        ev = _event(text[h.end(): nxt.start() if nxt else h.end() + 1500], posted)
        if ev:
            out.append(ev)
    return merge([e for e in out if not e.get("tbd")], [e for e in out if e.get("tbd")])   # met tijden gaat voor


# ── eigen lijst ──────────────────────────────────────────────────────────────
def parse_own(body: bytes) -> list[dict]:
    """Wat niet klopt wordt overgeslagen."""
    try:
        items = json.loads(body.decode("utf-8", "replace"))["events"]
    except (ValueError, TypeError, KeyError):
        return []
    out = []
    for it in items[:50] if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        a, z = parse_iso(it.get("start")), parse_iso(it.get("end"))
        try:
            mhz, norad = float(it.get("mhz")), int(it.get("norad", ISS))
        except (TypeError, ValueError):
            continue
        if not a or not z or not dt.timedelta(0) < z - a <= dt.timedelta(days=MAX_DAYS) or not 1 <= mhz <= 30000:
            continue
        url = str(it.get("url") or "")
        out.append({"sat": str(it.get("sat") or "ISS")[:24], "norad": norad, "start": iso(a), "end": iso(z),
                    "mhz": mhz, "mode": str(it.get("mode") or "")[:20], "title": str(it.get("title") or "")[:90],
                    "url": url if url.startswith("https://") else "", "off": bool(it.get("off"))})
    return out


def merge(*lists: list[dict]) -> list[dict]:
    """Samenvoegen; van overlappende uitzendingen van dezelfde satelliet blijft de eerste staan."""
    out: list[dict] = []
    for ev in (e for part in lists for e in part):
        if all(o["norad"] != ev["norad"] or ev["end"] <= o["start"] or ev["start"] >= o["end"] for o in out):
            out.append(ev)
    return sorted(out, key=lambda e: e["start"])


# ── cache en ophalen ─────────────────────────────────────────────────────────
def load_cache() -> dict:
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_cache(d: dict):
    try:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        write(CACHE_FILE, d)
    except OSError:
        pass


def is_due(cache: dict, minutes: float, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    wait = RETRY_S if cache.get("error") else minutes * 60 - 30
    return now - float(cache.get("tried", 0) or 0) >= wait


def may_fetch(cache: dict, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    return now - float(cache.get("tried", 0) or 0) >= MIN_INTERVAL_S


def fetch(cache: dict, http_get=None, now: float | None = None) -> tuple[dict, bool]:
    """(nieuwe cache, gelukt?). Blokkerend: in een thread. Lukt één van beide bronnen niet, dan
    blijft staan wat er van die bron al was; 'gelukt' gaat over ARISS (de eigen lijst mag ontbreken)."""
    if http_get is None:
        from .tle_sources import _http_get as http_get
    now = time.time() if now is None else now
    c = {**cache, "tried": now}
    try:
        c["ariss"], c["error"], c["t"] = parse_ariss(http_get(ARISS_URL, 20)), "", now
    except Exception as e:                       # noqa: BLE001 — geen verbinding is geen fout van de app
        c["error"] = str(e)[:80] or type(e).__name__
    try:
        c["own"] = parse_own(http_get(OWN_URL, 10))
    except Exception as e:                       # noqa: BLE001
        if "404" in str(e):
            c["own"] = []
    save_cache(c)
    return c, not c["error"]


# ── wat er te zien is ────────────────────────────────────────────────────────
def _t(ev: dict) -> tuple[dt.datetime, dt.datetime]:
    return parse_iso(ev["start"]), parse_iso(ev["end"])


def state(ev: dict, now: dt.datetime) -> str:
    a, z = _t(ev)
    return "past" if now >= z else "now" if now >= a else "soon"


def events(cache: dict, now: dt.datetime | None = None) -> list[dict]:
    """Lopend en komend (vroegste eerst), daarna wat kort geleden was (nieuwste eerst)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    evs = [e for e in merge(cache.get("own") or [], cache.get("ariss") or []) if not e.get("off")]
    old = [e for e in evs if state(e, now) == "past" and now - _t(e)[1] < dt.timedelta(days=KEEP_DAYS)]
    return [e for e in evs if state(e, now) != "past"] + old[::-1]


def iss_mhz(cache: dict, now: dt.datetime | None = None) -> float:
    """The SSTV frequency of the ISS: of the running or next transmission, else of the last one."""
    now = now or dt.datetime.now(dt.timezone.utc)
    evs = [e for e in merge(cache.get("own") or [], cache.get("ariss") or [])
           if e["norad"] == ISS and not e.get("off")]
    coming = [e for e in evs if state(e, now) != "past"]
    return (coming[0] if coming else evs[-1])["mhz"] if evs else ISS_MHZ


def key(ev: dict) -> str:
    return f"{ev['norad']}|{ev['start']}"


def find_tle(tles: dict, norad: int) -> tuple[str, str] | None:
    """Baangegevens op catalogusnummer: de naam verschilt per bron."""
    for l1, l2 in (tles or {}).values():
        try:
            if int(l1[2:7]) == norad:
                return l1, l2
        except (ValueError, TypeError):
            continue
    return None


def passes(ev: dict, tle: tuple[str, str] | None, lat: float, lon: float,
           now: dt.datetime | None = None, count: int = 5) -> list:
    """De eerstvolgende overkomsten tijdens de uitzending (hoogste stand minstens MIN_EL)."""
    from .sat_passes import predict_passes
    now = now or dt.datetime.now(dt.timezone.utc)
    if tle is None or state(ev, now) == "past":
        return []
    a, z = _t(ev)
    t = max(a, now - dt.timedelta(minutes=20))            # een lopende overkomst hoort erbij
    stop = min(z, now + dt.timedelta(days=PASS_DAYS))
    out: list = []
    while t < stop and len(out) < count:
        hours = min(24.0, (stop - t).total_seconds() / 3600)
        got = predict_passes({ev["sat"]: tle}, lat, lon, start=t, hours=hours + 0.3)
        out += [p for p in got if p.max_el >= MIN_EL and p.los > now and p.aos < stop
                and all(abs((p.los - o.los).total_seconds()) > 120 for o in out)]
        t += dt.timedelta(hours=hours)
    return out[:count]


def over_qth(ev: dict, tle: tuple[str, str] | None, lat: float, lon: float,
             now: dt.datetime | None = None) -> bool | None:
    """Does the satellite pass over the QTH (at least MIN_EL high) during this transmission? A running one:
    in what is left of it. None: no orbit data yet. Weeks ahead (or back) the pass times are off, but
    whether there is a pass at all in a period of days does not change."""
    from .sat_passes import predict_passes
    if tle is None:
        return None
    now = now or dt.datetime.now(dt.timezone.utc)
    a, z = _t(ev)
    t = max(a, now - dt.timedelta(minutes=20)) if state(ev, now) == "now" else a
    while t < z:
        hours = min(24.0, (z - t).total_seconds() / 3600)
        for p in predict_passes({ev["sat"]: tle}, lat, lon, start=t, hours=hours + 0.3):
            if p.max_el >= MIN_EL and p.aos < z and (state(ev, now) != "now" or p.los > now):
                return True
        t += dt.timedelta(hours=hours)
    return False


def due_alerts(evs: list[dict], passes_of: dict, sent: list, now: dt.datetime | None = None) -> list[tuple]:
    """Nieuwe meldingen: ("day", ev, begin), ("start", ev, eind) of ("pass", ev, pass). sent (lijst
    met sleutels) wordt bijgewerkt; elke melding komt één keer."""
    now = now or dt.datetime.now(dt.timezone.utc)
    out: list[tuple] = []

    def once(k: str) -> bool:
        if k in sent:
            return False
        sent.append(k)
        return True
    for ev in evs:
        if ev.get("tbd"):                                 # tijden nog niet bekend
            continue
        st, (a, z) = state(ev, now), _t(ev)
        if st == "soon" and a - now <= dt.timedelta(hours=DAY_BEFORE_H) and once(key(ev) + "|day"):
            out.append(("day", ev, a))
        if st == "now" and once(key(ev) + "|start"):
            out.append(("start", ev, z))
        for p in passes_of.get(key(ev), []):
            if dt.timedelta(0) < p.aos - now <= dt.timedelta(minutes=PASS_BEFORE_MIN) and p.aos >= a \
                    and once(f"{key(ev)}|{round(p.aos.timestamp() / 1200)}"):
                out.append(("pass", ev, p))
    del sent[:-200]
    return out
