"""
HAMIOS 6 — eenmalig instellingen overnemen uit HAMIOS 5.

HAMIOS 6 heeft een eigen config-map. Bij de eerste start zoekt het naar een
v5-config en biedt aan de instellingen die in beide versies hetzelfde betekenen
over te nemen. Het v5-bestand wordt alleen gelezen, nooit geschreven.

Niet overgenomen: v5-tegelindelingen, vensterposities en profielen (die gaan
over de v5-layout) en caches (TLE, EiBi, geschiedenis — die haalt v6 zelf op).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

# Velden die in v5 en v6 hetzelfde betekenen
IMPORT_KEYS: tuple[str, ...] = (
    # station
    "callsign", "qth_lat", "qth_lon", "qth_locator", "mode", "power", "antenna",
    "band_day_auto", "language",
    # CAT en rotor
    "cat_enabled", "cat_port", "cat_baud", "cat_databits", "cat_parity", "cat_stopbits",
    "cat_rtscts", "cat_dtr", "cat_rts", "cat_radio_type", "cat_civ_addr", "cat_data_mode",
    "rotor_type", "rotor_addr", "rotor_baud",
    # meldingen
    "k_alert", "k_alert_en", "xflare_alert_en", "band_alert", "band_alert_en", "alert_max",
    # watchlist
    "watchlist", "watch_open_only", "watch_notify",
    # satellieten
    "sat_selected", "sat_zone_ping", "sat_pass_alert", "sat_pass_min_el",
    "sat_back_h", "sat_fwd_h",
    # bliksem
    "lightning_fade", "lightning_radius", "lightning_rate", "lightning_beep",
    "lightning_beep_r", "lightning_warn_radius", "lightning_beep_pitch",
    "lightning_beep_duration", "lightning_alert_sound_enabled", "lightning_alert_pitch",
    "lightning_alert_duration", "lightning_anim_scale",
    # kaart en weergave
    "grat_step", "propmap_band", "dx_own_continent", "theme", "custom_theme",
    "refresh_interval", "show_splash",
    # kaartlagen (welke overlays aan staan)
    "show_night", "show_grayline", "show_aurora", "show_sun", "show_moon",
    "show_lightning", "lightning_overlay_visible", "show_dx_spots", "show_locator",
    "show_psk", "show_callsign_overlay", "show_drap", "show_propmap",
    "sat_visible", "sat_path", "sat_fp",
    # lettergroottes en iconen op de kaart
    "overlay_font_size", "maidenhead_font_size", "sat_font_size", "dx_map_font_size",
    "dx_font_size", "wspr_font_size", "callsign_overlay_font_size", "lightning_font_size",
    "sun_icon_px", "moon_icon_px", "sat_path_width",
)

_MARKER = "v5_import.json"


def candidate_paths(app_dir: str) -> list[str]:
    """Plaatsen waar een v5-config kan staan, meest waarschijnlijk eerst."""
    out = []
    env = os.environ.get("HAMIOS5_DIR", "").strip()
    if env:
        out.append(os.path.join(env, "config", "hamios_config.json"))
    parent = os.path.dirname(os.path.abspath(app_dir))
    for name in ("HAMIOS", "HAMIOS5", "HAMIOS 5"):
        out.append(os.path.join(parent, name, "config", "hamios_config.json"))
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        out.append(os.path.join(local, "HAMIOS", "config", "hamios_config.json"))
    # nooit de eigen v6-config als 'v5' zien
    own = os.path.normcase(os.path.abspath(os.path.join(app_dir, "config", "hamios_config.json")))
    seen, res = set(), []
    for p in out:
        n = os.path.normcase(os.path.abspath(p))
        if n != own and n not in seen:
            seen.add(n)
            res.append(p)
    return res


def find_v5_config(app_dir: str) -> str | None:
    for p in candidate_paths(app_dir):
        if os.path.isfile(p):
            return p
    return None


def already_asked(app_dir: str) -> bool:
    return os.path.exists(os.path.join(app_dir, "config", _MARKER))


def mark_asked(app_dir: str, source: str | None, imported: int):
    path = os.path.join(app_dir, "config", _MARKER)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"source": source, "imported": imported,
                   "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, f, indent=2)


def import_settings(v5_config_path: str, cfg) -> int:
    """Neem de IMPORT_KEYS over in cfg (in het geheugen). Geeft het aantal
    overgenomen velden terug. Leest het v5-bestand alleen."""
    with open(v5_config_path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        return 0
    n = 0
    for key in IMPORT_KEYS:
        if key not in data or not hasattr(cfg, key):
            continue
        default = getattr(cfg, key)
        val = data[key]
        try:
            if isinstance(default, bool):
                val = bool(val)
            elif isinstance(default, (int, float)) and not isinstance(val, (list, dict)):
                val = type(default)(val)
            elif isinstance(default, (list, dict)) and not isinstance(val, type(default)):
                continue
            elif isinstance(default, str):
                val = str(val)
        except (TypeError, ValueError):
            continue
        setattr(cfg, key, val)
        n += 1
    from modules.config import migrate_lightning_zones
    zones = migrate_lightning_zones(data)            # v5 toonde de zones alleen met de feed aan
    for key in ("show_lightning_alert_zone", "show_lightning_warn_zone"):
        if key in zones:
            setattr(cfg, key, bool(zones[key]))
    return n
