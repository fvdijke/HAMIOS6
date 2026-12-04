"""
HAMIOS 6.0.11 — raketlanceringen (Launch Library 2, The Space Devs).

Gratis, zonder sleutel, maar hooguit 15 verzoeken per uur per IP-adres. Eén ronde
= twee verzoeken (komende en recente lanceringen); de ronde loopt nooit vaker dan
MIN_INTERVAL_S, en na een weigering (429/403) of time-out wacht de bron BACKOFF_S.
Het resultaat staat in config/hamios_launches.json, zodat het paneel na een herstart
meteen iets toont zonder de API te benaderen.

Volgen: per lancering (id) of per aanbieder (naam, b.v. 'SpaceX'). Voor gevolgde
lanceringen geeft due_alerts() meldingen op T-60 en T-10 minuten en zodra de
uitkomst (gelukt / mislukt) bekend is.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import time

from ._appdir import APP_DIR

UPCOMING_URL = "https://ll.thespacedevs.com/2.3.0/launches/upcoming/?limit=25&mode=normal"
PREVIOUS_URL = "https://ll.thespacedevs.com/2.3.0/launches/previous/?limit=15&mode=normal"
THROTTLE_URL = "https://ll.thespacedevs.com/2.3.0/api-throttle/"   # telt niet mee voor de limiet
CACHE_FILE = os.path.join(APP_DIR, "config", "hamios_launches.json")
SITE = "thespacedevs.com"

MIN_INTERVAL_S = 10 * 60          # nooit vaker (gratis: 15 verzoeken per uur)
BACKOFF_S = 60 * 60               # na een weigering zonder opgegeven wachttijd
PREVIOUS_EVERY_S = 2 * 3600       # recente lanceringen (uitslagen) minder vaak
ALERT_MINUTES = (60, 10)          # melding zoveel minuten voor T-0
LIFTOFF_WINDOW_MIN = 15           # T-0-melding nog tot zoveel minuten na het geplande tijdstip
LIFTOFF_STATUS = ("Go", "In Flight", "Success")   # alleen dan is T-0 betrouwbaar

# status-afkortingen van LL2
DONE_OK = {"Success"}
DONE_BAD = {"Failure", "Partial Failure"}
STATUS_COLOR = {"Go": "#7CFC9A", "Success": "#7CFC9A", "TBC": "#FFD166", "TBD": "#9AA4B2",
                "Hold": "#FFA726", "In Flight": "#4FC3F7", "Failure": "#FF5C5C",
                "Partial Failure": "#FFA726"}


def _get(d, *path, default=""):
    for k in path:
        if not isinstance(d, dict):
            return default
        d = d.get(k)
    return default if d is None else d


def parse_iso(s: str) -> dt.datetime | None:
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(dt.timezone.utc)
    except ValueError:
        return None


def compact(r: dict) -> dict:
    """Het deel van een LL2-lancering dat HAMIOS gebruikt (klein genoeg voor de cache)."""
    name = r.get("name") or ""
    rocket = _get(r, "rocket", "configuration", "full_name") or _get(r, "rocket", "configuration", "name") \
        or name.split("|")[0].strip()
    mission = _get(r, "mission", "name") or (name.split("|", 1)[1].strip() if "|" in name else name)
    return {
        "id": r.get("id") or "",
        "name": name,
        "rocket": rocket,
        "mission": mission,
        "provider": _get(r, "launch_service_provider", "name"),
        "prov_abbr": _get(r, "launch_service_provider", "abbrev"),
        "status": _get(r, "status", "abbrev"),
        "status_name": _get(r, "status", "name"),
        "net": r.get("net") or "",
        "precision": _get(r, "net_precision", "abbrev"),
        "pad": _get(r, "pad", "name"),
        "location": _get(r, "pad", "location", "name"),
        "lat": _float(_get(r, "pad", "latitude", default=None)),
        "lon": _float(_get(r, "pad", "longitude", default=None)),
        "orbit": _get(r, "mission", "orbit", "abbrev"),
        "orbit_name": _get(r, "mission", "orbit", "name"),
        "customers": ", ".join(a.get("name", "") for a in (_get(r, "mission", "agencies", default=[]) or [])
                               if isinstance(a, dict) and a.get("name"))[:160],
        "mtype": _get(r, "mission", "type"),
        "desc": (_get(r, "mission", "description") or "")[:2000],
        "webcast": bool(r.get("webcast_live")),
        "fail": r.get("failreason") or "",
    }


def _float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse(body: bytes | str) -> list[dict]:
    d = json.loads(body)
    return [compact(r) for r in (d.get("results") or []) if isinstance(r, dict)]


# ── cache ───────────────────────────────────────────────────────────────────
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
        tmp = CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, CACHE_FILE)
    except OSError:
        pass


def seconds_until_allowed(cache: dict, now: float | None = None) -> float:
    now = time.time() if now is None else now
    nxt = max(float(cache.get("t", 0) or 0) + MIN_INTERVAL_S, float(cache.get("backoff_until", 0) or 0))
    return max(0.0, nxt - now)


def need_previous(cache: dict, now: float) -> bool:
    """Recente lanceringen ophalen? Elke PREVIOUS_EVERY_S, of eerder als een lancering
    uit de vorige 'komende' lijst inmiddels voorbij T-0 is (uitslag op komst)."""
    t_prev = float(cache.get("t_prev", 0) or 0)
    if not cache.get("previous") or now - t_prev >= PREVIOUS_EVERY_S:
        return True
    for x in cache.get("upcoming") or []:
        net = parse_iso(x.get("net"))
        if net and t_prev < net.timestamp() + 20 * 60 <= now:     # 20 min na T-0, na de vorige ophaalbeurt
            return True
    return False


def _room(get, need: int) -> float:
    """Wachttijd in seconden als er geen ruimte is voor 'need' verzoeken, anders 0.
    De throttle-vraag telt zelf niet mee; lukt die niet, dan gewoon proberen."""
    try:
        d = json.loads(get(THROTTLE_URL, 10))
        left = int(d.get("your_request_limit", 15)) - int(d.get("current_use", 0))
        if left < need:
            return max(60.0, float(d.get("next_use_secs", 0) or 0) + 30)
    except Exception:                         # noqa: BLE001 — alleen een voorzorg
        pass
    return 0.0


def fetch(cache: dict | None = None, http_get=None, now: float | None = None) -> tuple[dict, bool]:
    """Eén ronde (één of twee verzoeken). Geeft (cache, gelukt). Te vroeg, in back-off
    of geen ruimte binnen de limiet: de oude cache terug, zonder (geweigerd) verzoek."""
    from . import tle_sources as TS
    get = http_get or TS._http_get
    cache = dict(cache if cache is not None else load_cache())
    now = time.time() if now is None else now
    if seconds_until_allowed(cache, now) > 0:
        return cache, False
    with_prev = need_previous(cache, now)
    wait = _room(get, 2 if with_prev else 1)
    if wait:
        cache["backoff_until"] = now + wait
        cache["error"] = "limit"
        save_cache(cache)
        return cache, False
    try:
        up = parse(get(UPCOMING_URL, 20))
        prev = parse(get(PREVIOUS_URL, 20)) if with_prev else None
    except TS._FetchError as e:
        ra = float(getattr(e, "retry_after", 0) or 0)
        wait = ra + 30 if ra > 0 else (BACKOFF_S if e.hard else MIN_INTERVAL_S)
        cache["backoff_until"] = now + max(60.0, wait)
        cache["error"] = "limit" if "429" in str(e) else str(e)
        save_cache(cache)
        return cache, False
    except (ValueError, TypeError) as e:
        cache["backoff_until"] = now + MIN_INTERVAL_S
        cache["error"] = f"bad data: {e}"[:80]
        save_cache(cache)
        return cache, False
    cache.update({"t": now, "upcoming": up, "backoff_until": 0, "error": ""})
    if prev is not None:
        cache.update({"previous": prev, "t_prev": now})
    save_cache(cache)
    return cache, True


def is_due(cache: dict, minutes: float, now: float | None = None) -> bool:
    """Tijd voor een nieuwe ronde (0 minuten = bron uit)."""
    if minutes <= 0:
        return False
    now = time.time() if now is None else now
    if seconds_until_allowed(cache, now) > 0:
        return False
    return now - float(cache.get("t", 0) or 0) >= minutes * 60 - 30


# ── lijsten en volgen ───────────────────────────────────────────────────────
def providers(launches: list[dict]) -> list[str]:
    seen = {}
    for x in launches:
        p = x.get("provider")
        if p:
            seen[p] = seen.get(p, 0) + 1
    return sorted(seen, key=lambda p: (-seen[p], p.lower()))


def is_followed(x: dict, ids, provs) -> bool:
    return x.get("id") in set(ids or ()) or x.get("provider") in set(provs or ())


def upcoming(cache: dict, now: dt.datetime | None = None) -> list[dict]:
    """Komende lanceringen, gesorteerd op T-0. Wat volgens de klok al voorbij is maar
    nog niet als 'previous' binnen is, blijft staan (statussen 'In Flight' e.d.)."""
    rows = [x for x in cache.get("upcoming") or [] if parse_iso(x.get("net"))]
    return sorted(rows, key=lambda x: parse_iso(x["net"]))


def recent(cache: dict) -> list[dict]:
    rows = [x for x in cache.get("previous") or [] if parse_iso(x.get("net"))]
    return sorted(rows, key=lambda x: parse_iso(x["net"]), reverse=True)


def next_followed(cache: dict, ids, provs, now: dt.datetime | None = None) -> dict | None:
    now = now or dt.datetime.now(dt.timezone.utc)
    for x in upcoming(cache):
        if is_followed(x, ids, provs) and parse_iso(x["net"]) > now - dt.timedelta(minutes=30):
            return x
    return None


def countdown(net: dt.datetime, now: dt.datetime | None = None) -> str:
    """'T-2d 04:13:09', 'T-00:09:12' of 'T+00:01:30'."""
    now = now or dt.datetime.now(dt.timezone.utc)
    s = int((net - now).total_seconds())
    sign = "-" if s >= 0 else "+"
    s = abs(s)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"T{sign}{d}d {h:02d}:{m:02d}:{s:02d}" if d else f"T{sign}{h:02d}:{m:02d}:{s:02d}"


def due_alerts(cache: dict, ids, provs, sent: set, now: dt.datetime | None = None) -> list[tuple[str, dict, int]]:
    """Meldingen die nu aan de beurt zijn: ('soon', lancering, minuten), ('liftoff',
    lancering, 0) op T-0 en ('result', lancering, 0). 'sent' houdt bij wat al gemeld
    is (wordt bijgewerkt)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    out = []
    for x in upcoming(cache):
        if not is_followed(x, ids, provs) or x.get("status") not in ("Go", "TBC", "Hold", "TBD", "In Flight"):
            continue
        left = (parse_iso(x["net"]) - now).total_seconds() / 60
        if left <= 0:                                # T-0: lancering (volgens planning) nu
            key = f"{x['id']}@0"
            if left > -LIFTOFF_WINDOW_MIN and key not in sent and x.get("status") in LIFTOFF_STATUS:
                sent.update({key} | {f"{x['id']}@{m}" for m in ALERT_MINUTES})
                out.append(("liftoff", x, 0))
            continue
        for m in ALERT_MINUTES:                      # alleen de dichtstbijzijnde drempel
            key = f"{x['id']}@{m}"
            if left <= m and key not in sent:
                for m2 in ALERT_MINUTES:
                    if m2 >= m:
                        sent.add(f"{x['id']}@{m2}")
                out.append(("soon", x, max(0, round(left))))
                break
    for x in recent(cache):
        key = f"{x['id']}@result"
        if key in sent or not is_followed(x, ids, provs):
            continue
        if x.get("status") in DONE_OK | DONE_BAD:
            sent.add(key)
            if (now - parse_iso(x["net"])).total_seconds() < 12 * 3600:   # oude uitslagen niet melden
                out.append(("result", x, 0))
    return out
