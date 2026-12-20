"""
HAMIOS — bewaarde CAT-instellingen (Instellingen › CAT › Bewaarde instellingen).

Een werkende combinatie (radiotype, poort, snelheid, Hamlib-model, …) onder een naam
bewaren, om erop terug te vallen als een andere instelling niet werkt.
In een eigen bestand: config/hamios_cat_setups.json.
"""

from __future__ import annotations

import json
import os

from ._appdir import APP_DIR

KEYS = ("cat_radio_type", "cat_port", "cat_baud", "cat_databits", "cat_parity", "cat_stopbits",
        "cat_rtscts", "cat_dtr", "cat_rts", "cat_civ_addr", "cat_data_mode",
        "cat_hamlib_model", "cat_hamlib_name", "cat_rigctld_path",
        "cat_band_antenna")                     # antenna port per band (warning only)


def path() -> str:
    return os.path.join(APP_DIR, "config", "hamios_cat_setups.json")


def load() -> list[dict]:
    """[{'name': str, 'values': {...}}], op naam gesorteerd."""
    try:
        with open(path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    out = [d for d in data if isinstance(d, dict) and d.get("name") and isinstance(d.get("values"), dict)]
    return sorted(out, key=lambda d: d["name"].lower())


def _write(items: list[dict]):
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    tmp = path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path())


def snapshot(cfg) -> dict:
    return {k: getattr(cfg, k) for k in KEYS if hasattr(cfg, k)}


def save(name: str, cfg) -> dict:
    """Huidige CAT-instellingen onder deze naam bewaren (zelfde naam = overschrijven)."""
    name = name.strip()
    items = [d for d in load() if d["name"].lower() != name.lower()]
    entry = {"name": name, "values": snapshot(cfg)}
    items.append(entry)
    _write(items)
    return entry


def remove(name: str):
    _write([d for d in load() if d["name"] != name])


def apply(cfg, name: str) -> bool:
    """Bewaarde instellingen terugzetten in cfg; False als de naam niet bestaat."""
    entry = next((d for d in load() if d["name"] == name), None)
    if entry is None:
        return False
    for k, v in entry["values"].items():
        if k in KEYS and hasattr(cfg, k):
            setattr(cfg, k, v)
    return True


def describe(values: dict) -> str:
    """Korte samenvatting voor de tooltip: 'Yaesu FT-950 · COM5 · 38400'."""
    radio = values.get("cat_hamlib_name") if str(values.get("cat_radio_type", "")).startswith("Hamlib (") \
        else values.get("cat_radio_type")
    parts = [str(radio or "?"), str(values.get("cat_port") or "—")]
    if values.get("cat_baud"):
        parts.append(str(values["cat_baud"]))
    ants = values.get("cat_band_antenna") or {}
    for port in sorted({int(p) for p in ants.values()}):      # 'ANT 2: 160m 80m'
        parts.append(f"ANT {port}: " + " ".join(b for b, p in ants.items() if int(p) == port))
    return " · ".join(parts)
