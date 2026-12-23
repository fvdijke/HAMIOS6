"""HAMIOS — tijdzone van de QTH (timezonefinder), met cache."""

# ── Tijdzone van de QTH ───────────────────────────────────────────────────────
# TimezoneFinder() laden kost ~2,5 s (polygonen van alle tijdzones); opzoeken
# daarna < 1 ms. Eén gedeelde instantie, en per QTH de uitkomst bewaard in
# config/hamios_tz_cache.json — bij een volgende start is er niets te laden.

import json as _json
import os as _os
import threading as _threading

_TF = None
_TF_LOCK = _threading.Lock()


def _tz_cache_file() -> str:
    from ._appdir import APP_DIR
    return _os.path.join(APP_DIR, "config", "hamios_tz_cache.json")


def _tz_key(lat: float, lon: float) -> str:
    return f"{lat:.2f},{lon:.2f}"


def tz_name_cached(lat: float, lon: float) -> str | None:
    try:
        with open(_tz_cache_file(), encoding="utf-8") as f:
            return _json.load(f).get(_tz_key(lat, lon))
    except (OSError, ValueError, AttributeError):
        return None


def tz_name_lookup(lat: float, lon: float) -> str | None:
    """Tijdzonenaam via TimezoneFinder (traag bij de eerste keer) en in de cache zetten."""
    global _TF
    try:
        with _TF_LOCK:
            if _TF is None:
                from timezonefinder import TimezoneFinder
                _TF = TimezoneFinder()
            name = _TF.timezone_at(lat=lat, lng=lon)
    except Exception:
        return None
    if name:
        try:
            path = _tz_cache_file()
            try:
                with open(path, encoding="utf-8") as f:
                    data = _json.load(f)
            except (OSError, ValueError):
                data = {}
            data[_tz_key(lat, lon)] = name
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                _json.dump(data, f)
            _os.replace(tmp, path)
        except OSError:
            pass
    return name
