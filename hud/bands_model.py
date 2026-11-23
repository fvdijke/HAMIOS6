"""
HAMIOS 6 — rekenwerk voor het Bands-scherm (geen Qt-widgets, los te testen).

  radar_grid       openheid per band per UTC-uur van vandaag (band radar)
  level_for        kans (%) → 0 gesloten · 1 matig · 2 goed · 3 uitstekend
  SpotHistory      DX-spots per band in 12 blokjes over een te kiezen venster (15 min … 1 jaar)
  best_directions  per band de DX-regio met de grootste kans nu
  next_change      eerstvolgende uur waarop een band opengaat of sluit
  try_freq         frequentie om te proberen (mode-filter: Alle/FT8/CW/SSB)
"""

from __future__ import annotations

import datetime as _dt

from modules import advisor as _adv
from modules import propagation as P

# De banden op de radar en in de lijst (HF; 6 m niet: zie mock-ups)
RADAR_BANDS = ["160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m"]
THRESHOLDS = (20, 50, 80)          # grenzen gesloten | matig | goed | uitstekend


def level_for(pct: float) -> int:
    lvl = 0
    for t in THRESHOLDS:
        if pct >= t:
            lvl += 1
    return lvl


def day_start(now: _dt.datetime | None = None) -> _dt.datetime:
    now = now or _dt.datetime.now(_dt.timezone.utc)
    return now.astimezone(_dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def radar_grid(engine, lat: float, lon: float, snr_db: float = 0.0,
               now: _dt.datetime | None = None, dx: bool = True,
               min_km: float = 1000) -> dict[str, list[int]]:
    """{band: [pct voor 00, 01, … 23 UTC]} voor de huidige UTC-dag (midden van het uur).

    Per uur het hoogste van: de kans boven de eigen QTH (dichtbij/NVIS) en de
    beste padkans naar een DX-regio (dx=True) — dezelfde maat als het advies,
    zodat radar, bandlijst en briefing elkaar niet tegenspreken."""
    start = day_start(now)
    bands = [(b, f) for b, f in P.BANDS if b in RADAR_BANDS]
    regions = [(rl, ro) for _n, rl, ro in P.DX_REGIONS
               if P._dist_km(lat, lon, rl, ro) >= min_km] if dx else []
    grid = {b: [0] * 24 for b in RADAR_BANDS}
    for h in range(24):
        t = start + _dt.timedelta(hours=h, minutes=30)
        best = dict(engine.conditions(lat, lon, t, snr_db, now=now, bands=bands).band_pct)
        for rl, ro in regions:
            pct = engine.path_detail(lat, lon, rl, ro, t, snr_db, bands=bands)["pct"]
            for b, v in pct.items():
                if v > best.get(b, 0):
                    best[b] = v
        for b in RADAR_BANDS:
            grid[b][h] = int(best.get(b, 0))
    return grid


def next_change(grid: dict[str, list[int]], now: _dt.datetime) -> tuple[int, str, str] | None:
    """(uur, band, 'opens'|'closes') — eerste wisseling tussen open (≥50 %) en dicht
    na het huidige uur, tot middernacht UTC. None als er niets verandert."""
    h0 = now.astimezone(_dt.timezone.utc).hour
    for h in range(h0 + 1, 24):
        for b in reversed(RADAR_BANDS):            # hoge banden eerst
            was, nu = grid[b][h - 1] >= 50, grid[b][h] >= 50
            if was != nu:
                return h, b, "opens" if nu else "closes"
    return None


# Te kiezen vensters voor de kolom Activiteit (minuten)
ACTIVITY_WINDOWS = [15, 60, 180, 360, 720, 1440, 7 * 1440, 30 * 1440, 90 * 1440, 365 * 1440]
_KEEP_MIN = 1440                   # fijne gegevens (per spot) zo lang in het geheugen
_KEEP_HOURS = 366 * 24             # telling per uur zo lang bewaard


class SpotHistory:
    """DX-spots per band, voor de kolom Activiteit (12 blokjes over een te kiezen venster).

    - Per spot (uniek op tijd+call+freq) voor de laatste 24 uur, in het geheugen.
    - Per uur een telling per band, bewaard in een klein JSON-bestand (tot een jaar),
      voor vensters van dagen, weken en maanden. Na een herstart worden spots die
      al geteld waren niet nog eens geteld.
    Alleen spots die binnenkomen terwijl HAMIOS draait worden geteld.
    """

    def __init__(self, window_min: int = 60, path: str | None = None):
        self.window = _dt.timedelta(minutes=window_min)      # standaardvenster (compatibel)
        self._seen: dict[tuple, tuple[_dt.datetime, str]] = {}
        self._hourly: dict[str, dict[str, int]] = {}         # "YYYY-MM-DDTHH" → {band: n}
        self._path = path
        self._until: _dt.datetime | None = None              # tot hier al geteld (vorige sessie)
        self._dirty = False
        self._saved_at: _dt.datetime | None = None
        if path:
            self._load()

    # ── opslag ───────────────────────────────────────────────────────────────
    def _load(self):
        import json
        try:
            with open(self._path, encoding="utf-8") as f:
                data = json.load(f)
            self._hourly = {k: {b: int(n) for b, n in v.items()} for k, v in data.get("hourly", {}).items()}
            u = data.get("until")
            self._until = _dt.datetime.fromisoformat(u) if u else None
        except (OSError, ValueError, AttributeError, TypeError):
            self._hourly, self._until = {}, None

    def save(self, now: _dt.datetime | None = None):
        if not self._path or not self._dirty:
            return
        import json
        import os
        latest = max((t for t, _b in self._seen.values()), default=None)
        until = max(x for x in (latest, self._until) if x is not None) if (latest or self._until) else None
        data = {"until": until.isoformat() if until else None, "hourly": self._hourly}
        tmp = self._path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self._path), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"))
            os.replace(tmp, self._path)
            self._dirty = False
            self._saved_at = now or _dt.datetime.now(_dt.timezone.utc)
        except OSError:
            pass

    # ── spots ────────────────────────────────────────────────────────────────
    def add(self, spots: list[dict], now: _dt.datetime | None = None):
        now = now or _dt.datetime.now(_dt.timezone.utc)
        for s in spots:
            band = s.get("band") or ""
            if not band:
                continue
            key = (s.get("time", ""), s.get("dx", ""), round(float(s.get("freq_khz") or 0), 1))
            if key in self._seen:
                continue
            t = _spot_time(s.get("time", ""), now)
            self._seen[key] = (t, band)
            if self._until is None or t > self._until:
                hk = t.strftime("%Y-%m-%dT%H")
                slot = self._hourly.setdefault(hk, {})
                slot[band] = slot.get(band, 0) + 1
                self._dirty = True
        cutoff = now - _dt.timedelta(minutes=_KEEP_MIN)
        self._seen = {k: v for k, v in self._seen.items() if v[0] >= cutoff}
        oldest = (now - _dt.timedelta(hours=_KEEP_HOURS)).strftime("%Y-%m-%dT%H")
        if self._hourly and min(self._hourly) < oldest:
            self._hourly = {k: v for k, v in self._hourly.items() if k >= oldest}
        if self._dirty and (self._saved_at is None or now - self._saved_at >= _dt.timedelta(minutes=10)):
            self.save(now)

    def activity(self, now: _dt.datetime | None = None, window_min: int | None = None) -> dict[str, list[int]]:
        """Per band 12 blokjes over het venster (oudste links, nu rechts)."""
        now = now or _dt.datetime.now(_dt.timezone.utc)
        win = int(window_min or self.window.total_seconds() // 60)
        out: dict[str, list[int]] = {}
        if win <= _KEEP_MIN:
            step = win / 12
            for t, band in self._seen.values():
                age = (now - t).total_seconds() / 60
                if 0 <= age < win:
                    out.setdefault(band, [0] * 12)[11 - int(age // step)] += 1
            return out
        hours = win / 60
        step = hours / 12
        top = now.replace(minute=0, second=0, microsecond=0)
        for hk, bands in self._hourly.items():
            try:
                t = _dt.datetime.strptime(hk, "%Y-%m-%dT%H").replace(tzinfo=_dt.timezone.utc)
            except ValueError:
                continue
            age = (top - t).total_seconds() / 3600
            if 0 <= age < hours:
                i = 11 - int(age // step)
                for band, n in bands.items():
                    out.setdefault(band, [0] * 12)[i] += n
        return out

    def counts(self, now: _dt.datetime | None = None, window_min: int | None = None) -> dict[str, int]:
        return {b: sum(v) for b, v in self.activity(now, window_min).items()}


def _spot_time(hhmm: str, now: _dt.datetime) -> _dt.datetime:
    """'14:35' (UTC, vandaag of gisteren rond middernacht) → datetime; anders 'nu'."""
    try:
        h, m = (int(x) for x in hhmm.split(":"))
        t = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if t > now + _dt.timedelta(minutes=5):
            t -= _dt.timedelta(days=1)
        return t
    except (ValueError, AttributeError):
        return now


def best_directions(engine, lat: float, lon: float, snr_db: float = 0.0,
                    now: _dt.datetime | None = None, min_km: float = 1000) -> dict[str, tuple[str, int]]:
    """{band: (regio, pct)} — per band de verste-niet-eigen regio met de hoogste kans."""
    best: dict[str, tuple[str, int]] = {}
    for name, rlat, rlon in P.DX_REGIONS:
        if P._dist_km(lat, lon, rlat, rlon) < min_km:
            continue
        pct = engine.path_band_pct(lat, lon, rlat, rlon, now, snr_db)
        for b in RADAR_BANDS:
            p = int(pct.get(b, 0))
            if p > best.get(b, ("", -1))[1]:
                best[b] = (name, p)
    return best


def try_freq(band: str, mode_filter: str, cfg_mode: str = "SSB") -> tuple[str, float]:
    """(mode, kHz) om op deze band te proberen. 'All' gebruikt de eigen mode,
    met dezelfde regels als het advies (geen SSB op 30 m e.d.)."""
    mode = cfg_mode if mode_filter == "All" else mode_filter
    mode = _adv._mode_for(mode, 100, band)
    return mode, float(_adv._freq_for(mode, band))
